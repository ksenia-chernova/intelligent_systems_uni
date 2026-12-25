import customtkinter as ctk
from PIL import Image, ImageDraw, ImageOps
import numpy as np
import torch
import torch.nn.functional as F
import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import os

# ============================================================
# РАСПОЗНАВАТЕЛЬ СИМВОЛОВ (CNN, обученная на системных шрифтах)
# ============================================================
class CharRecognizer:
    def __init__(self, model_path="cyrillic_char_cnn.pt"):
        self.model = None
        self.classes = None
        self.img_size = 32
        self.model_path = model_path
        self.is_loaded = False

    def load_model(self):
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(
                f"Модель {self.model_path} не найдена. "
                "Сначала запустите: python train_cyrillic_cnn.py")
        from train_cyrillic_cnn import CharCNN
        ckpt = torch.load(self.model_path, map_location="cpu", weights_only=False)
        model = CharCNN(num_classes=len(ckpt["classes"]))
        model.load_state_dict(ckpt["state_dict"])
        model.eval()
        self.model = model
        self.classes = ckpt["classes"]
        self.img_size = ckpt.get("img_size", 32)
        self.is_loaded = True

    @staticmethod
    def center_and_resize(img, size):
        arr = np.array(img)
        mask = arr < 200
        if not mask.any():
            return None
        ys, xs = np.where(mask)
        crop = img.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        w, h = crop.size
        side = max(w, h)
        canvas = Image.new("L", (side + 8, side + 8), 255)
        canvas.paste(crop, ((side + 8 - w) // 2, (side + 8 - h) // 2))
        return canvas.resize((size, size), Image.LANCZOS)

    def predict(self, image_pil, top_k=3):
        if not self.is_loaded:
            return None, []
        gray = ImageOps.grayscale(image_pil)
        img = self.center_and_resize(gray, self.img_size)
        if img is None:
            return None, []
        x = torch.FloatTensor(np.array(img) / 255.0)[None, None]
        with torch.no_grad():
            probs = F.softmax(self.model(x), dim=1)[0].numpy()
        top = probs.argsort()[::-1][:top_k]
        return self.classes[top[0]], [(self.classes[i], float(probs[i])) for i in top]


# ============================================================
# GUI
# ============================================================
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Распознавание рукописных символов (кириллица + цифры)")
        self.geometry("900x720")
        self.resizable(False, False)
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.recognizer = CharRecognizer()
        self.image = Image.new("RGB", (400, 400), (255, 255, 255))
        self.draw = ImageDraw.Draw(self.image)
        self.last_x = self.last_y = None
        self._build_ui()
        self._load_model_async()

    def _build_ui(self):
        ctk.CTkLabel(self, text="Распознавание рукописных символов",
                     font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(12, 2))

        main = ctk.CTkFrame(self)
        main.pack(pady=10, padx=16, fill="both", expand=True)

        # --- Левая часть: холст + кнопки ---
        left = ctk.CTkFrame(main)
        left.pack(side="left", padx=16, pady=16)

        self.canvas = tk.Canvas(left, width=400, height=400, bg="white", cursor="cross")
        self.canvas.pack(pady=8)
        self.canvas.bind("<Button-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._draw)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "last_x", None))

        btns = ctk.CTkFrame(left)
        btns.pack(pady=8)
        ctk.CTkButton(btns, text="🗑️ Очистить", command=self._clear,
                      width=140, height=40).pack(side="left", padx=5)
        self.predict_btn = ctk.CTkButton(btns, text="🔍 Распознать", command=self._predict,
                                         width=140, height=40, fg_color="green",
                                         hover_color="darkgreen")
        self.predict_btn.pack(side="left", padx=5)
        ctk.CTkButton(btns, text="💾 Сохранить", command=self._save,
                      width=140, height=40).pack(side="left", padx=5)

        # --- Правая часть: результат ---
        right = ctk.CTkFrame(main, width=360)
        right.pack(side="right", padx=16, pady=16, fill="both", expand=True)

        self.status = ctk.CTkLabel(right, text="⏳ Загрузка модели...",
                                   text_color="orange")
        self.status.pack(pady=10)

        rf = ctk.CTkFrame(right)
        rf.pack(pady=8, fill="x", padx=12)
        ctk.CTkLabel(rf, text="Результат распознавания:",
                     font=ctk.CTkFont(size=14, weight="bold")).pack(pady=4)
        self.result = ctk.CTkLabel(rf, text="—",
                                   font=ctk.CTkFont(size=32, weight="bold"))
        self.result.pack(pady=10)
        self.top3 = ctk.CTkLabel(rf, text="",
                                 font=ctk.CTkFont(size=13), wraplength=320)
        self.top3.pack(pady=4)

    def _load_model_async(self):
        def worker():
            try:
                self.recognizer.load_model()
                self.status.configure(text="Модель загружена", text_color="green")
                self.predict_btn.configure(state="normal")
            except FileNotFoundError as e:
                self.status.configure(text=f"{e}", text_color="red")
                self.predict_btn.configure(state="disabled")
        threading.Thread(target=worker, daemon=True).start()

    # --- Рисование ---
    def _press(self, e):
        self.last_x, self.last_y = e.x, e.y

    def _draw(self, e):
        if self.last_x is not None:
            self.canvas.create_line(self.last_x, self.last_y, e.x, e.y,
                                    width=22, fill="black", capstyle="round")
            self.draw.line([self.last_x, self.last_y, e.x, e.y], fill=0, width=22)
        self.last_x, self.last_y = e.x, e.y

    def _clear(self):
        self.canvas.delete("all")
        self.image = Image.new("RGB", (400, 400), (255, 255, 255))
        self.draw = ImageDraw.Draw(self.image)
        self.result.configure(text="—", text_color="black")
        self.top3.configure(text="")

    def _predict(self):
        if not self.recognizer.is_loaded:
            messagebox.showwarning("Модель не загружена",
                                   "Дождитесь окончания загрузки или проверьте файл модели.")
            return
        self.result.configure(text="⏳ ...", text_color="blue")
        self.top3.configure(text="")
        self.update()

        sym, top3 = self.recognizer.predict(self.image)
        if sym:
            self.result.configure(text=sym, text_color="green")
            self.top3.configure(text="  |  ".join(
                f"{c}: {p*100:.1f}%" for c, p in top3))
        else:
            self.result.configure(text="Пусто", text_color="orange")
            self.top3.configure(text="Нарисуйте символ")

    def _save(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")])
        if path:
            self.image.save(path)


if __name__ == "__main__":
    App().mainloop()