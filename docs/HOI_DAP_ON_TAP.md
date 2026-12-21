# DoodleMind: hỏi đáp ôn tập trước khi bảo vệ

Tài liệu này dành cho nhóm (Trần Quốc Bảo, Lê Minh Quân) tự ôn. Mọi con số dưới đây lấy từ `results/*.json` và khớp với báo cáo.

## 1. Câu hỏi chung

**Đề tài làm gì, một câu?**
Game vẽ tay: người chơi vẽ một từ trong 20 giây, CLIP đoán sau mỗi nét vẽ, BLIP tả bức vẽ, trả lời câu hỏi và chỉ ra nó nhìn vào nét nào.

**Tại sao không làm ứng dụng tìm ảnh như lần trước?**
Thầy nhận xét bài cũ thiên về lý thuyết. Lần này mọi phần lý thuyết đều phục vụ một ứng dụng chạy được. Mỗi quyết định trong app (mức độ khó, độ dày nét, câu mẫu, số hình mẫu) đều lấy từ thí nghiệm có số đo.

**Có huấn luyện mô hình không?**
Không fine-tune. CLIP và BLIP dùng nguyên trọng số đã huấn luyện sẵn. Phần "học" duy nhất là tính trung bình vector của vài hình mẫu (prototype). Phép này không cần gradient và chạy trong vài giây.

**Dữ liệu là gì?**
Quick, Draw! của Google (giấy phép CC BY 4.0). Gồm 345 lớp, mỗi lớp 40 hình, tổng 13.800 hình từ 130 nước (92 hình từ Việt Nam). 10 hình đầu của mỗi lớp làm hình mẫu (3.450 hình). 30 hình còn lại làm tập test (10.350 hình). Tập test không bao giờ dùng để chọn tham số.

## 2. Phần A và B: mô hình

**CLIP hoạt động thế nào?**
CLIP có hai bộ mã hoá riêng: ViT-B/16 cho ảnh và Transformer 12 lớp cho chữ. Mỗi bên chiếu ra vector 512 chiều rồi chuẩn hoá. Khi huấn luyện trên 400 triệu cặp ảnh và chú thích, CLIP học cho cặp đúng có cosine cao, cặp sai có cosine thấp. Hàm mất mát là cross-entropy đối xứng theo hàng và theo cột của ma trận tương đồng, chia cho nhiệt độ τ học được (1/τ tối đa 100).

**Làm sao CLIP phân loại mà không cần huấn luyện (zero-shot)?**
Ghép 345 tên lớp vào 5 câu mẫu, ví dụ "a doodle of a {}." hay "a black and white sketch of a {}.". Mã hoá các câu bằng bộ mã hoá chữ, lấy trung bình rồi chuẩn hoá thành ma trận W (345 × 512). Ảnh vẽ x được phân loại bằng softmax(100 · W x). Bộ mã hoá chữ "viết" ra bộ phân loại cho mình.

**Connector của CLIP là gì?**
CLIP không có mạng connector riêng. Hai phép chiếu tuyến tính (768 → 512 bên ảnh, 512 → 512 bên chữ) là cầu nối duy nhất, và việc kết hợp xảy ra ở tích vô hướng cuối cùng (late fusion). Để so sánh: BLIP-2 dùng Q-Former, LLaVA dùng một lớp chiếu MLP đưa token ảnh vào mô hình ngôn ngữ lớn.

**BLIP khác CLIP thế nào?**
BLIP có cross-attention giữa chữ và ảnh (intermediate fusion), nên nó viết được chú thích (LM), trả lời câu hỏi (VQA) và chấm một cặp ảnh và câu là khớp hay không (ITM). BLIP chậm hơn: 0,47 giây cho một chú thích, trong khi CLIP đoán mất 0,04 giây. Vì vậy CLIP đoán sau mỗi nét, còn BLIP chỉ chạy khi bấm nút.

**Heatmap lấy từ đâu?**
Grad-CAM trên cross-attention lớp thứ 8 của bộ mã hoá ITM trong BLIP. Lấy attention của từ cần giải thích lên các mảnh ảnh, nhân với gradient của điểm ITM, giữ phần dương, rồi phủ lên bức vẽ.

**Modality gap là gì, sao lại quan trọng?**
Vector ảnh và vector chữ của CLIP nằm ở hai vùng khác nhau của không gian. Vì thế không thể cộng vector hình mẫu với vector chữ. Nhóm cộng điểm số thay vì cộng vector:
`logit = 100·cos(x, t_c) + α·100·cos(x, p_c)`.

## 3. Phần C: ứng dụng

**App có mấy chế độ?**
Bốn chế độ:
1. Thử thách 20 giây: có mức độ khó, tính điểm và bảng xếp hạng.
2. Vẽ tự do và hỏi AI: đoán theo nhãn tuỳ chọn (gõ được tiếng Việt), BLIP tả, BLIP trả lời câu hỏi, heatmap.
3. AI vẽ cho bạn: gõ tên con vật hay đồ vật, CLIP tìm trong 13.800 bức vẽ thật bức khớp nhất với chữ đó rồi vẽ lại từng nét.
4. Xem AI đoán từng nét: phát lại một hình thật theo thứ tự nét vẽ.

**Mức độ Dễ, Vừa, Khó lấy từ đâu?**
Từ độ chính xác đo được trên tập test cho từng lớp (thí nghiệm E3, với 10 hình mẫu):
- Dễ: từ 60% trở lên (81 lớp);
- Vừa: từ 30% đến 60% (158 lớp);
- Khó: dưới 30% (106 lớp).

Bốn lớp không thể vẽ cho ra hồn bị loại khỏi game: camouflage, animal migration, squiggle, line.

**Ảnh từ canvas được xử lý ra sao?**
1. Lấy phần có mực.
2. Cắt hình vuông quanh nét vẽ.
3. Thu về 216 px, đệm 20 px thành 256 px.
4. Nếu nét quá mảnh, làm dày lên bằng MaxFilter để giống nét 6 px trong dữ liệu.
5. Nhị phân hoá thành nét đen trên nền trắng.

Mục tiêu là ảnh từ canvas giống ảnh render từ dữ liệu nhất có thể.

**"AI vẽ cho bạn" hoạt động thế nào? AI có tự vẽ ra hình mới không?**
Không. Đây là tìm ảnh bằng chữ (text-to-image retrieval, Hướng 3 của đề). Chữ người chơi gõ được CLIP mã hoá bằng 5 câu mẫu thành một vector chữ, rồi so cosine với vector ảnh của 13.800 bức vẽ (tính sẵn lúc mở app). Nếu chữ là một trong 345 loại thì chỉ tìm trong loại đó và lấy bức "điển hình" nhất; chữ lạ như "a motorcycle", "kitten" thì tìm trong toàn bộ và ra nghĩa gần nhất. Bức được chọn là bức vẽ thật, nên vẽ lại được đúng thứ tự nét của người vẽ. Cuối cùng BLIP tả lại bức đó để kiểm tra. Muốn AI tự sinh hình mới thì cần mô hình sinh ảnh (diffusion), không phải CLIP hay BLIP.

## 4. Thí nghiệm: con số cần nhớ

| | Kết quả chính |
|---|---|
| E1: mô hình và câu mẫu | CLIP ViT-B/16 với trung bình 5 câu mẫu đạt top-1 25,4% (top-5 47,4%) trên 345 lớp; đoán bừa chỉ được 0,3%. Nhãn trần đạt 22,0%; câu "a photo of" còn kém hơn câu "a drawing of". BLIP ITC đạt 22,7%; CLIP B/32 đạt 23,4%. |
| E2: cần vẽ bao nhiêu | Nửa đầu bức vẽ gần như không đoán đúng. Trung vị lần đầu đoán đúng là ở 80% lượng mực. 54,8% số hình đúng ở một thời điểm nào đó trong lúc vẽ, trong khi hình hoàn chỉnh chỉ đúng 43,1%. |
| E3: học từ vài hình | 10 hình mẫu và chữ: 41,4% (top-5 69,7%). Chỉ hình mẫu: 40,6%. Một hình mẫu (18,8%) còn kém hơn chỉ dùng chữ (25,4%). α = 4 chọn trên tập validation. 291 lớp tăng, 36 lớp giảm (swing set 0 → 70%, bicycle 83 → 53%). |
| E4: độ dày nét | 3 đến 6 px tốt nhất (khoảng 25,7%). 16 px giảm còn 17,2%. Đảo màu (nét trắng nền đen) đạt 24,8%. |
| E5: BLIP | Chú thích chứa đúng tên lớp 18,8%; câu trả lời VQA chứa đúng tên lớp 16,8%. Xếp hạng lại top-5 của CLIP bằng BLIP ITM: 24,8%, so với CLIP một mình 24,9%, tức không giúp được. 146/345 chú thích có cụm "white background". |
| E6: tốc độ (M1) | CLIP đoán 0,038 s; BLIP heatmap 0,153 s; trả lời 0,149 s; chú thích 0,467 s. |
| E7: test qua giao diện thật | Script mở Chrome và vẽ lại 60 hình bằng chuột. Qua app đạt 38,3%, render trực tiếp đạt 45,0%; hai cách cùng đoán một từ đầu tiên ở 53,3% số hình. Phần làm sạch ảnh chỉ mất dưới 1 điểm (mô phỏng: 42,3% so với 42,9%). |

## 5. Câu hỏi khó thầy có thể hỏi

**Tại sao chỉ 25%? Thấp quá vậy?**
345 lớp, đoán bừa chỉ được 0,3%, nên 25% là gấp khoảng 85 lần ngẫu nhiên. Đúng trong top-5 là 47%. Hình Quick, Draw! được vẽ trong 20 giây, nhiều hình ngay cả người cũng khó đoán: chỉ 10,7% hình mà chính bộ phân loại của Google không nhận ra được CLIP đoán đúng. Thêm 10 hình mẫu thì lên 41,4% mà vẫn không cần huấn luyện.

**Sao không fine-tune cho chính xác hơn?**
Fine-tune chắc chắn sẽ cao hơn. Nhưng mục tiêu là cho thấy VLM làm được gì ngay khi lấy về, và giữ nguyên CLIP thì cùng một không gian vector dùng được cho cả đoán hình lẫn tìm hình bằng chữ. Báo cáo ghi rõ đây là giới hạn và là hướng phát triển.

**α = 4 nằm ở biên của khoảng thử, vậy có tối ưu không?**
Chưa chắc tối ưu, và báo cáo ghi rõ là giới hạn (mục 5.4). Từ α = 2 (36,0%) lên α = 4 (36,3%) chỉ tăng 0,3 điểm, nên đường cong đã gần bằng phẳng.

**Tại sao BLIP không sửa được lỗi của CLIP?**
Trong top-5 của CLIP, đáp án đúng có mặt 46,8% số lần, nhưng BLIP ITM chọn lại cũng chỉ được 24,8%. BLIP được huấn luyện trên ảnh chụp, nên với hình vẽ đơn giản nó cũng nhầm giống CLIP. Phương pháp hai tầng từng giúp nhiều với ảnh chụp (bài trước tăng 24 điểm) lại không giúp gì với hình vẽ. Bài học: miền dữ liệu quan trọng hơn kích thước mô hình.

**Tại sao qua giao diện lại thấp hơn (38% so với 45%)?**
Chỉ có 60 hình, mỗi hình tương đương 1,7 điểm. Chênh lệch là 6 hình mất và 2 hình được. Phần làm sạch ảnh được kiểm tra riêng trên 690 hình và chỉ mất dưới 1 điểm. Phần còn lại đến từ trình duyệt (sự kiện chuột, cách Sketchpad tự vẽ nét) và từ yếu tố ngẫu nhiên. Hai cách chỉ đồng ý 53% vì nhiều hình nằm sát ranh giới giữa 2 đến 3 lớp. Lần chạy đầu cho 33,3% là do lỗi của script test: nó đọc kết quả trước khi nét cuối được xử lý. Nhóm đã sửa và ghi rõ trong báo cáo.

**Vì sao "a photo of" lại kém hơn?**
Câu đó bảo mô hình tìm một bức ảnh chụp, trong khi đầu vào là nét vẽ đen trắng. Câu "a drawing of" hay "a doodle of" khớp với miền dữ liệu hơn, tăng khoảng 3 điểm.

**Nét vẽ người Việt có khác không?**
Chưa đo được trên quy mô lớn: chỉ có 92 hình từ VN trong dữ liệu. Đây là giới hạn đã ghi trong báo cáo. Game lưu lại mọi bức vẽ, nên nếu nhóm chơi đủ nhiều thì có thể chạy `plays.py` để đo.

## 6. Demo: kịch bản 3 phút

1. Tab "20-second challenge", chọn mức Easy, bấm New round, vẽ (ví dụ đám mây, mặt trời). Chỉ vào top-5 thay đổi theo từng nét.
2. Tab "Free drawing & ask the AI": vẽ con mèo. Bấm "Ask BLIP to describe it", hỏi "is it an animal?", bấm heatmap cho chữ "cat".
3. Tab "The AI draws for you": gõ "con mèo" rồi gõ "a motorcycle" (chữ không có trong 345 loại) để thấy CLIP vẫn tìm ra xe máy. Bấm "Vẽ hình khác" để xem bức khớp thứ hai.
4. Tab "Watch the AI think": chọn bicycle hoặc cat để thấy AI đổi ý theo từng nét.

Khởi động trước buổi bảo vệ khoảng 2 phút:

```bash
cd /Users/apple/study/CV/doodle-project && .venv/bin/python app.py
```

Sau đó mở http://127.0.0.1:7860. Không cần internet, nhưng phải giữ thư mục `~/.cache/huggingface`.
