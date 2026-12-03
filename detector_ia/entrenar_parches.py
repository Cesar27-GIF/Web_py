"""Entrena el detector v3 por parches nativos. Uso: python entrenar_parches.py --epocas 6"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, WeightedRandomSampler

from parches import CLASES, Parches, construir, guardar


def items_de(raiz: Path, rol: str, extras: list[Path] | None = None) -> list[tuple[Path, int, str]]:
    man = json.loads((raiz / "manifest.json").read_text(encoding="utf-8"))
    out = [
        (raiz / e["ruta"], CLASES.index("ia" if e["etiqueta"] == "ia" else "real"), e["fuente"])
        for e in man
        if e["rol"] == rol
    ]
    for extra in extras or []:  # carpetas con real/ e ia/ (fotos propias, ChatGPT, Wikimedia...)
        for clase in CLASES:
            for f in sorted((extra / clase).glob("*")):
                if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                    out.append((f, CLASES.index(clase), f"{extra.name}_{clase}"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", type=Path, default=Path("data_v3"))
    ap.add_argument(
        "--extra",
        type=Path,
        nargs="*",
        default=[Path("fotos_entrenamiento"), Path("fotos_usuario")],
    )
    ap.add_argument("--init", type=Path, default=None)
    ap.add_argument("--pct-inicio", type=float, default=0.15)
    ap.add_argument("--arq", default="resnet18")
    ap.add_argument("--epocas", type=int, default=6)
    ap.add_argument("--lote", type=int, default=32)
    ap.add_argument("--pasos-por-epoca", type=int, default=400)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--salida", type=Path, default=Path("modelos/parches.pt"))
    a = ap.parse_args()
    torch.manual_seed(0)
    random.seed(0)

    todo = items_de(a.raiz, "train", a.extra)
    rnd = random.Random(1)
    rnd.shuffle(todo)
    nval = max(1, len(todo) // 10)
    val, tr = todo[:nval], todo[nval:]
    print(f"train {len(tr)}  val {len(val)}")

    # Muestreo equilibrado: 50 % real / 50 % IA, y entre fuentes de cada clase por igual
    cont: dict = {}
    for _, y, f in tr:
        cont[(y, f)] = cont.get((y, f), 0) + 1
    # Cada fuente pesa ~sqrt(n); las carpetas extra (ChatGPT, Wikimedia, propias) tienen ≥10 %.
    cuota: dict = {}
    for y in (0, 1):
        g = {k: cont[k] ** 0.5 for k in cont if k[0] == y}
        c = {k: v / sum(g.values()) for k, v in g.items()}
        for k in c:
            if k[1].endswith(("_real", "_ia")):
                c[k] = max(c[k], 0.10)
        tot = sum(c.values())
        cuota.update({k: v / tot for k, v in c.items()})
    pesos = [cuota[(y, f)] / cont[(y, f)] for _, y, f in tr]
    muestreo = WeightedRandomSampler(pesos, a.pasos_por_epoca * a.lote, replacement=True)
    dl_tr = DataLoader(
        Parches([(r, y) for r, y, _ in tr], True),
        batch_size=a.lote,
        sampler=muestreo,
        num_workers=a.workers,
        persistent_workers=True,
    )
    dl_val = DataLoader(
        Parches([(r, y) for r, y, _ in val], False), batch_size=64, num_workers=a.workers
    )

    m = construir(a.arq)
    if a.init:
        m.load_state_dict(torch.load(a.init, map_location="cpu", weights_only=False)["estado"])
    opt = torch.optim.AdamW(m.parameters(), lr=a.lr, weight_decay=1e-2)
    total = a.epocas * a.pasos_por_epoca
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=a.lr, total_steps=total, pct_start=a.pct_inicio
    )
    crit = nn.CrossEntropyLoss(label_smoothing=0.05)
    mejor, hist = 1e9, []
    for ep in range(a.epocas):
        t0 = time.time()
        m.train()
        perdida = acierto = n = 0
        for x, y in dl_tr:
            opt.zero_grad()
            s = m(x)
            loss = crit(s, y)
            loss.backward()
            opt.step()
            sched.step()
            perdida += loss.item() * len(y)
            acierto += (s.argmax(1) == y).sum().item()
            n += len(y)
        m.eval()
        vl = va = vn = 0
        with torch.no_grad():
            for x, y in dl_val:
                s = m(x)
                vl += crit(s, y).item() * len(y)
                va += (s.argmax(1) == y).sum().item()
                vn += len(y)
        h = {
            "epoca": ep + 1,
            "loss": perdida / n,
            "acc": acierto / n,
            "val_loss": vl / vn,
            "val_acc": va / vn,
            "seg": round(time.time() - t0),
        }
        hist.append(h)
        print(h, flush=True)
        if h["val_loss"] < mejor:
            mejor = h["val_loss"]
            guardar(a.salida, m, a.arq, {"epoca": ep + 1})
    a.salida.with_suffix(".json").write_text(json.dumps(hist, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
