"""Model wrappers: CLIP guesses what a sketch shows, BLIP describes it and answers questions."""
import os
from functools import lru_cache

# download.py has already stored the models, so nothing here needs the internet.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from transformers import (
    BlipForConditionalGeneration,
    BlipForImageTextRetrieval,
    BlipForQuestionAnswering,
    BlipProcessor,
    CLIPModel,
    CLIPProcessor,
)

if torch.cuda.is_available():
    DEVICE = "cuda"
elif torch.backends.mps.is_available():
    DEVICE = "mps"
else:
    DEVICE = "cpu"
# Half precision keeps all models within 8 GB of memory. CPUs need full precision.
DTYPE = torch.float32 if DEVICE == "cpu" else torch.float16


def load(cls, name, dtype=DTYPE):
    return cls.from_pretrained(name, dtype=dtype).to(DEVICE).eval()


class Clip:
    """Two separate encoders. Image and text meet only in the final dot product."""

    def __init__(self, name="openai/clip-vit-base-patch16"):
        self.model = load(CLIPModel, name)
        self.processor = CLIPProcessor.from_pretrained(name)

    @torch.no_grad()
    def encode_images(self, images):
        x = self.processor(images=images, return_tensors="pt").to(DEVICE, DTYPE)
        return F.normalize(self.model.get_image_features(**x).float(), dim=-1).cpu()

    @torch.no_grad()
    def encode_texts(self, texts):
        x = self.processor(text=texts, return_tensors="pt", padding=True, truncation=True).to(DEVICE)
        return F.normalize(self.model.get_text_features(**x).float(), dim=-1).cpu()


class BlipMatcher:
    """BLIP retrieval model. It can compare image and text in two ways:

    ITC: cosine similarity of two separate embeddings, the same idea as CLIP.
    ITM: the text encoder reads the image through cross-attention and a small
         classifier says "match" or "no match". More accurate, but every
         image-text pair needs its own forward pass.
    """

    ENC_TOKEN = 30523  # [ENC] replaces [CLS] when the encoder works in ITM mode

    def __init__(self, name="Salesforce/blip-itm-base-coco"):
        self.model = load(BlipForImageTextRetrieval, name)
        self.processor = BlipProcessor.from_pretrained(name)

    def tokens(self, texts):
        return self.processor.tokenizer(
            texts, return_tensors="pt", padding=True, truncation=True, max_length=35
        ).to(DEVICE)

    @torch.no_grad()
    def image_tokens(self, images):
        """Patch features (577 x 768 per image). These can be stored and reused."""
        x = self.processor.image_processor(images=images, return_tensors="pt")
        return self.model.vision_model(x.pixel_values.to(DEVICE, DTYPE)).last_hidden_state

    @torch.no_grad()
    def itc_images(self, image_tokens):
        return F.normalize(self.model.vision_proj(image_tokens[:, 0]).float(), dim=-1).cpu()

    @torch.no_grad()
    def itc_texts(self, texts):
        t = self.tokens(texts)
        h = self.model.text_encoder(t.input_ids, attention_mask=t.attention_mask).last_hidden_state
        return F.normalize(self.model.text_proj(h[:, 0]).float(), dim=-1).cpu()

    def itm_logits(self, image_tokens, texts):
        """Return [no match, match] logits for aligned image-text pairs."""
        t = self.tokens(texts)
        ids = t.input_ids.clone()
        ids[:, 0] = self.ENC_TOKEN
        mask = torch.ones(image_tokens.shape[:2], dtype=torch.long, device=DEVICE)
        h = self.model.text_encoder(
            ids,
            attention_mask=t.attention_mask,
            encoder_hidden_states=image_tokens,
            encoder_attention_mask=mask,
        ).last_hidden_state
        return self.model.itm_head(h[:, 0]).float()

    @torch.no_grad()
    def match_prob(self, image_tokens, texts):
        return self.itm_logits(image_tokens, texts).softmax(-1)[:, 1].cpu()

    def heatmap(self, image, text, layer=8):
        """Grad-CAM on one cross-attention layer: where does each word look?

        Returns (words, maps). maps[i] is a 24 x 24 array for words[i].
        """
        kept = {}

        def keep(_module, _inputs, output):
            output[1].retain_grad()
            kept["attention"] = output[1]

        cross = self.model.text_encoder.encoder.layer[layer].crossattention.self
        image_tokens = self.image_tokens([image]).detach().requires_grad_(True)
        hook = cross.register_forward_hook(keep)
        try:
            with torch.enable_grad():
                logit = self.itm_logits(image_tokens, [text])[0, 1]
                # Scaling keeps small half-precision gradients from rounding to zero.
                (logit * 256).backward()
        finally:
            hook.remove()
            self.model.zero_grad(set_to_none=True)
        attention = kept["attention"]
        cam = (attention.detach() * attention.grad.clamp(min=0)).float().mean(1)[0]
        cam = cam[:, 1:].reshape(-1, 24, 24).cpu().numpy()  # drop the image [CLS] token

        ids = self.tokens([text]).input_ids[0].tolist()
        pieces = self.processor.tokenizer.convert_ids_to_tokens(ids)
        words, maps = [], []
        for piece, m in list(zip(pieces, cam))[1:-1]:
            if piece.startswith("##"):
                words[-1] += piece[2:]
                maps[-1] = maps[-1] + m
            else:
                words.append(piece)
                maps.append(m)
        return words, maps


class BlipCaptioner:
    def __init__(self, name="Salesforce/blip-image-captioning-base"):
        self.model = load(BlipForConditionalGeneration, name)
        self.processor = BlipProcessor.from_pretrained(name)

    @torch.no_grad()
    def caption(self, images, beams=3, prompt="a picture of", min_new_tokens=6):
        """BLIP was fine-tuned with this prompt, so we give it the same start.

        The minimum length stops answers such as "a building" or "a dog".
        """
        text = [prompt] * len(images) if prompt else None
        x = self.processor(images=images, text=text, return_tensors="pt").to(DEVICE, DTYPE)
        out = self.model.generate(**x, num_beams=beams, min_new_tokens=min_new_tokens, max_new_tokens=30)
        texts = self.processor.batch_decode(out, skip_special_tokens=True)
        return [t.strip().removeprefix(prompt).strip() for t in texts]


class BlipVqa:
    def __init__(self, name="Salesforce/blip-vqa-base"):
        self.model = load(BlipForQuestionAnswering, name)
        self.processor = BlipProcessor.from_pretrained(name)

    @torch.no_grad()
    def answer(self, image, question, beams=3):
        x = self.processor(images=image, text=question, return_tensors="pt").to(DEVICE, DTYPE)
        out = self.model.generate(**x, num_beams=beams, max_new_tokens=10)
        return self.processor.decode(out[0], skip_special_tokens=True).strip()


def overlay(image, heat):
    """Draw a 24 x 24 heatmap on top of an image."""
    from matplotlib import colormaps

    heat = (heat - heat.min()) / (np.ptp(heat) + 1e-8)
    big = Image.fromarray((heat * 255).astype("uint8")).resize(image.size, Image.BICUBIC)
    big = np.asarray(big) / 255.0
    color = colormaps["jet"](big)[..., :3] * 255
    alpha = 0.15 + 0.45 * big[..., None]
    mixed = np.asarray(image.convert("RGB")) * (1 - alpha) + color * alpha
    return Image.fromarray(mixed.astype("uint8"))


# Each model is loaded once, the first time it is needed.
clip = lru_cache(None)(Clip)
matcher = lru_cache(None)(BlipMatcher)
captioner = lru_cache(None)(BlipCaptioner)
vqa = lru_cache(None)(BlipVqa)
