"""
Обучение CNN распознаванию рукописных символов (русские буквы + цифры).
Эталонные данные генерируются из системных шрифтов Windows с аугментациями.
Запустить один раз: python train_cyrillic_cnn.py
Результат: файл cyrillic_char_cnn.pt
"""
import os
import random
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader, random_split
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ---------- Параметры ----------
CLASSES = list("АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ") + list("0123456789")
NUM_CLASSES = len(CLASSES)          # 43
IMG_SIZE = 32
SAMPLES_PER_CLASS = 400
EPOCHS = 12
BATCH_SIZE = 64
MODEL_PATH = "cyrillic_char_cnn.pt"

# Системные шрифты (Windows) — используем как эталон по заданию лабы
FONT_CANDIDATES = [
    "arial.ttf", "arialbd.ttf", "times.ttf", "timesbd.ttf",
    "comic.ttf", "comicbd.ttf", "verdana.ttf", "verdanab.ttf",
    "georgia.ttf", "tahoma.ttf", "tahomabd.ttf", "trebucbd.ttf",
    "calibri.ttf", "calibrib.ttf", "courbd.ttf", "impact.ttf",
]

def load_fonts():
    fonts = []
    for name in FONT_CANDIDATES:
        try:
            for size in (64, 80, 96):
                fonts.append(ImageFont.truetype(name, size))
        except OSError:
            continue
    if not fonts:
        fonts = [ImageFont.load_default()]
    print(f"🔤 Загружено шрифтов: {len(fonts)}")
    return fonts

# ---------- Генерация данных ----------
def center_and_resize(img, size=IMG_SIZE, pad=4):
    arr = np.array(img)
    mask = arr < 200
    if not mask.any():
        return None
    ys, xs = np.where(mask)
    crop = img.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    w, h = crop.size
    side = max(w, h)
    canvas = Image.new("L", (side + 2 * pad, side + 2 * pad), 255)
    canvas.paste(crop, ((side + 2 * pad - w) // 2, (side + 2 * pad - h) // 2))
    return canvas.resize((size, size), Image.LANCZOS)

def render_char(ch, font, rng):
    img = Image.new("L", (128, 128), 255)
    d = ImageDraw.Draw(img)
    bbox = d.textbbox((0, 0), ch, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (128 - w) // 2 - bbox[0] + rng.randint(-6, 6)
    y = (128 - h) // 2 - bbox[1] + rng.randint(-6, 6)
    stroke = rng.choice([0, 0, 1, 2, 3])
    d.text((x, y), ch, fill=0, font=font,
           stroke_width=stroke, stroke_fill=0)
    img = img.rotate(rng.uniform(-18, 18), resample=Image.BILINEAR, fillcolor=255)
    if rng.random() < 0.5:
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 1.5)))
    arr = np.array(img).astype(np.float32)
    arr += np.random.normal(0, rng.uniform(2, 10), arr.shape)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return center_and_resize(img)

def build_dataset(fonts):
    rng = random.Random(42)
    np.random.seed(42)
    X, y = [], []
    for label, ch in enumerate(CLASSES):
        for _ in range(SAMPLES_PER_CLASS):
            font = rng.choice(fonts)
            img = render_char(ch, font, rng)
            if img is None:
                continue
            X.append(np.array(img, dtype=np.float32) / 255.0)
            y.append(label)
        print(f"  ✅ {ch} ({label + 1}/{len(CLASSES)})")
    X = np.stack(X)[:, None, :, :]
    y = np.array(y, dtype=np.int64)
    return torch.FloatTensor(X), torch.LongTensor(y)

# ---------- Модель ----------
class CharCNN(nn.Module):
    def __init__(self, num_classes=NUM_CLASSES):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(64, 128, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(128 * 4 * 4, 256), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(256, num_classes),
        )
    def forward(self, x):
        return self.classifier(self.features(x))

# ---------- Обучение ----------
class TensorDatasetWrap(Dataset):
    def __init__(self, X, y):
        self.X, self.y = X, y
    def __len__(self): return len(self.y)
    def __getitem__(self, i): return self.X[i], self.y[i]

def main():
    print("🎨 Генерация обучающих данных из системных шрифтов...")
    fonts = load_fonts()
    X, y = build_dataset(fonts)
    print(f"📊 Датасет: {X.shape[0]} изображений, {NUM_CLASSES} классов")

    ds = TensorDatasetWrap(X, y)
    train_n = int(0.9 * len(ds))
    train_ds, val_ds = random_split(ds, [train_n, len(ds) - train_n],
                                    generator=torch.Generator().manual_seed(0))
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=256)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = CharCNN().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    scheduler = torch.optim.lr_scheduler.StepLR(opt, step_size=5, gamma=0.5)
    best_acc = 0.0

    for epoch in range(EPOCHS):
        model.train()
        total_loss = 0
        for xb, yb in train_loader:
            xb, yb = xb.to(device), yb.to(device)
            opt.zero_grad()
            loss = F.cross_entropy(model(xb), yb)
            loss.backward()
            opt.step()
            total_loss += loss.item() * len(xb)
        scheduler.step()

        model.eval()
        correct = total = 0
        with torch.no_grad():
            for xb, yb in val_loader:
                xb, yb = xb.to(device), yb.to(device)
                pred = model(xb).argmax(1)
                correct += (pred == yb).sum().item()
                total += len(yb)
        acc = correct / total
        print(f"Epoch {epoch+1}/{EPOCHS}  loss={total_loss/train_n:.4f}  val_acc={acc:.4f}")

        if acc > best_acc:
            best_acc = acc
            torch.save({"state_dict": model.state_dict(),
                        "classes": CLASSES, "img_size": IMG_SIZE}, MODEL_PATH)

    print(f"\n🏆 Готово! Лучшая точность на валидации: {best_acc:.2%}")
    print(f"💾 Модель сохранена: {MODEL_PATH}")

if __name__ == "__main__":
    main()