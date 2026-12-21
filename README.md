# DoodleMind: vẽ đi, AI đoán!

Trò chơi vẽ hình cho AI đoán. Bạn vẽ một từ tiếng Anh, **CLIP** đoán lại sau mỗi nét vẽ, còn **BLIP** tả bức vẽ, trả lời câu hỏi về nó và chỉ ra chỗ nó nhìn.
Chạy hoàn toàn trên máy, không cần mạng, chơi được trên điện thoại qua Wi-Fi.

Đồ án môn Thị giác máy tính, Đại học Tôn Đức Thắng, 2026.
Trần Quốc Bảo (523K0033), Lê Minh Quân (523K0049).

![Đoán ra rồi: CLIP nhận ra cây gậy bóng chày sau 1,8 giây](figures/web_solved.png)

| Trang chủ | Kết quả một ván | Trên điện thoại |
|---|---|---|
| ![Trang chủ dạng cuốn sổ](figures/web_home.png) | ![Màn kết quả](figures/web_result.png) | ![Màn chơi trên điện thoại](figures/web_phone.png) |

## Chạy thử

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python download.py       # mô hình (~2 GB) và 13.800 tranh Quick, Draw! (7 MB)
.venv/bin/python app.py            # mở http://127.0.0.1:7860
.venv/bin/python app.py --lan      # cho điện thoại, laptop cùng Wi-Fi vào chơi
```

Với `--lan`, máy chủ in ra địa chỉ để bạn bè mở (ví dụ `http://192.168.2.37:7860`), trang chủ cũng hiện địa chỉ này. Mọi người dùng chung một bảng kỷ lục.
Lần chạy đầu, app tính sẵn đặc trưng của 3.450 tranh mẫu (khoảng một phút) rồi lưu vào `data/examples.pt`.

## Luật chơi "Thử thách"

Lấy cảm hứng từ các game một nút: vào chơi ngay, ván ngắn, chỉ một con số để vượt, thua thì chơi lại liền.

- Có **3 tim**. Mỗi từ, CLIP phải đoán đúng (lựa chọn số một) trước khi hết giờ.
- Hết giờ hoặc bấm Bỏ qua thì mất 1 tim và mất chuỗi. Hết tim là hết ván.
- Đồng hồ bắt đầu 20 giây, mỗi từ đoán ra bớt 1 giây, thấp nhất 10 giây.
- Từ dễ trước, khó dần. Độ khó lấy từ độ chính xác đo được của CLIP trên từng từ (`results/per_class.json`).
- Điểm mỗi từ = 10 + 90 × phần thời gian còn lại, nhân chuỗi đúng liền: x1, x1,5 sau 3 từ, x2 sau 6 từ, tối đa x3.
- Bảng kỷ lục giữ ván cao nhất của mỗi người. Máy chủ giữ đồng hồ và tính điểm, trình duyệt không gian lận được.

Bốn chế độ, mỗi chế độ có một robot riêng với 8 biểu cảm đổi theo độ tự tin của CLIP:

| Chế độ | Làm gì | Mô hình |
|---|---|---|
| Thử thách | Vẽ liên hoàn, 3 tim, tính điểm | CLIP phân loại 345 lớp |
| Vẽ tự do | Vẽ gì cũng được, hỏi thêm AI | CLIP, cộng BLIP tả tranh, hỏi đáp, bản đồ chú ý |
| AI vẽ hộ | Gõ một từ, AI tìm tranh khớp nhất trong 13.800 tranh rồi vẽ lại từng nét | CLIP tìm ảnh bằng chữ |
| AI nghĩ | Phát lại một tranh thật, xem CLIP đổi ý theo từng nét | CLIP |

Tài khoản là tuỳ chọn: ai cũng nhập tên rồi chơi được; tạo tài khoản thì giữ riêng tên đó và kỷ lục.

## Hai mô hình AI và những gì đã cải thiện

Cả hai mô hình dùng **không huấn luyện lại** (không fine-tune). Mọi cải thiện nằm ở cách đưa dữ liệu vào và cách đọc kết quả ra, nên app chạy được trên laptop.
Số liệu dưới đây đo trên 345 lớp của Quick, Draw!, với tập kiểm tra tách riêng khỏi tranh mẫu (`evaluate.py`, kết quả trong `results/`).

### CLIP: từ 22,0 % lên 41,4 % đoán đúng ngay lần đầu

| Bước | Thay đổi | Top-1 | Top-5 |
|---|---|---|---|
| Gốc | CLIP ViT-B/16, nhãn chỉ là tên lớp (`"cat"`) | 22,0 % | 40,8 % |
| 1. Câu mô tả | `"a drawing of a cat."` thay cho `"cat"` | 25,2 % | 46,9 % |
| 2. Gộp 5 câu mô tả | Trung bình 5 câu kiểu tranh vẽ (drawing, sketch, doodle, line drawing, child's drawing) | 25,4 % | 47,4 % |
| 3. Thêm tranh mẫu | Mỗi lớp thêm 10 tranh mẫu làm "nguyên mẫu" phía ảnh, cộng với điểm phía chữ; trọng số α = 4 chọn trên tập kiểm định | **41,4 %** | **69,7 %** |

![Độ chính xác theo số tranh mẫu mỗi lớp](figures/fewshot_chart.png)

- **Chọn mô hình**: ViT-B/16 hơn ViT-B/32 khoảng 2 điểm (25,4 % so với 23,4 %) mà vẫn đoán trong khoảng 40 ms trên chip Apple (MPS, half precision).
- **Tranh mẫu là cải thiện lớn nhất**: thêm 16 điểm top-1. Chỉ dùng tranh mẫu (bỏ phần chữ) đạt 40,6 %; gộp cả hai được 41,4 %. Chỉ 2 tranh mỗi lớp đã lên 31,1 %.
- **Làm sạch khung vẽ**: tranh người chơi vẽ được cắt sát nét, căn giữa, thu về 256 px như dữ liệu Quick, Draw!, và nét quá mảnh được làm dày lại. Thí nghiệm độ dày nét cho thấy nét 3–6 px tốt nhất (25,7 %), nét 16 px tụt còn 17,2 %, nên app cố định cỡ bút và tự chỉnh độ dày.
- **Đoán sớm**: khi tranh mới có 80 % số nét, bản có tranh mẫu đã đoán đúng 29,1 %, gần gấp đôi bản chỉ dùng chữ (17,6 %). Điều này quyết định game có vui hay không, vì CLIP phải đoán ra trước khi hết giờ.

![Độ chính xác khi tranh mới vẽ được một phần](figures/early_chart.png)

**Kiểm thử qua trình duyệt thật** (`e2e.py`): 60 tranh thật được vẽ lại từng nét lên khung vẽ của app trong Chrome. CLIP đoán đúng 38,3 % qua app, so với 45,0 % khi đưa thẳng tranh gốc vào; phần chênh là do đường đi qua khung vẽ.

### BLIP: dùng để giải thích, không để chấm điểm

BLIP (base, Salesforce) làm ba việc trong "Vẽ tự do": tả bức vẽ, trả lời câu hỏi tiếng Anh, và vẽ **bản đồ chú ý**.

| Cách dùng | Kết quả đo | Nhận xét |
|---|---|---|
| Tả tranh, mồi `"a picture of"` | 18,6 % câu tả gọi đúng tên vật | |
| Tả tranh, mồi `"a drawing of"` | 18,8 % | Mồi "tranh vẽ" nhỉnh hơn chút, app dùng mồi này |
| Hỏi "what is this a drawing of?" | 16,8 % trả lời đúng vật | |
| Dùng BLIP xếp lại 5 đoán đầu của CLIP | 24,8 % (CLIP một mình 24,9 %) | Không cải thiện, nên game chỉ dùng CLIP để chấm điểm |

- **Bản đồ chú ý**: lấy gradient của điểm "khớp ảnh–chữ" (ITM) theo lớp cross-attention số 8 của BLIP (Grad-CAM). Màu nóng là chỗ BLIP nhìn khi đọc tên lớp mà CLIP đoán.
- **Tả bức vẽ nhanh nhất**: hết ván, BLIP tả bức người chơi được đoán ra nhanh nhất, để ván chơi kết thúc bằng một câu vui.
- Tốc độ: tả tranh 0,47 giây, trả lời câu hỏi 0,15 giây, bản đồ chú ý 0,15 giây.

BLIP được huấn luyện trên ảnh chụp nên đọc tranh nét đen trắng kém CLIP nhiều. Vì vậy nó giữ vai giải thích và trò chuyện, còn việc đoán để tính điểm giao cho CLIP.

![BLIP tả tranh và bản đồ chú ý](figures/heatmaps_sketch.png)

### Hiệu năng máy chủ

Đo trên MacBook (MPS): một người đoán mất khoảng 45 ms; 16 người vẽ cùng lúc thì mỗi lần đoán khoảng 0,6 giây, tổng khoảng 27 lần đoán mỗi giây.
Gom nhiều bức vào một lần chạy CLIP đã được thử nhưng không nhanh hơn, vì chip đồ hoạ đã chạy hết công suất, nên app giữ cách đoán từng bức cho đơn giản.

## Thí nghiệm

```bash
.venv/bin/python evaluate.py models style fewshot early blip speed   # ghi results/*.json
.venv/bin/python figures.py                                          # ghi figures/*.png
.venv/bin/python plays.py                                            # thống kê các ván đã chơi
.venv/bin/python app.py &   # rồi ở terminal khác:
uv run --with playwright python e2e.py 60 && .venv/bin/python e2e_score.py
```

## Mã nguồn

| File | Nội dung |
|---|---|
| `doodle.py` | vẽ nét, làm sạch khung vẽ, bộ đoán CLIP (câu mô tả + tranh mẫu) |
| `vlm.py` | bọc CLIP và BLIP, bản đồ chú ý Grad-CAM |
| `game.py` | luật chơi, điểm, bảng kỷ lục, API JSON |
| `auth.py` | tài khoản tuỳ chọn: đăng ký, đăng nhập, giữ tên |
| `app.py` | máy chủ: game ở `/`, API ở `/api`, giao diện Gradio cũ ở `/lab` |
| `web/` | trang game: HTML, CSS phong cách vẽ tay, JavaScript, font và icon đặt sẵn |
| `evaluate.py`, `figures.py` | thí nghiệm E1–E6 và biểu đồ |
| `e2e.py`, `e2e_score.py` | E7: vẽ tranh thật lên khung vẽ trong Chrome và chấm điểm |
| `docs/build/` | mã nguồn báo cáo và slide |
| `DESIGN.md` | quyết định thiết kế giao diện: màu, font, robot, luật chơi |

Dữ liệu: [Quick, Draw!](https://github.com/googlecreativelab/quickdraw-dataset) của Google, giấy phép CC BY 4.0.
Mô hình: [CLIP ViT-B/16](https://huggingface.co/openai/clip-vit-base-patch16) của OpenAI; [BLIP](https://huggingface.co/Salesforce/blip-image-captioning-base) captioning, VQA và ITM của Salesforce.
