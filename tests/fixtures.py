"""Gera um "descarregamento de cartão" falso com FFmpeg para testes e demo.

Uso manual:  python3 tests/fixtures.py /caminho/destino
"""
from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

SONY_XML = """<?xml version="1.0" encoding="UTF-8"?>
<NonRealTimeMeta xmlns="urn:schemas-professionalDisc:nonRealTimeMeta:ver.2.20" lastUpdate="2026-11-20T10:00:00-03:00">
  <Duration value="{frames}"/>
  <CreationDate value="{created}"/>
  <VideoFormat>
    <VideoFrame videoCodec="AVC_3840_2160_HP@L51" captureFps="{cap}" formatFps="23.98p"/>
  </VideoFormat>
  <Device manufacturer="Sony" modelName="{model}" serialNo="0000001"/>
  <AcquisitionRecord>
    <Group name="CameraUnitMetadataSet">
      <Item name="CaptureGammaEquation" value="s-log3-cine"/>
      <Item name="CaptureColorPrimaries" value="S-Gamut3.Cine"/>
    </Group>
  </AcquisitionRecord>
</NonRealTimeMeta>
"""


def _ff(out: Path, seconds: float, vf: str = "", audio: bool = True, src: str = "testsrc2") -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", f"{src}{':' if '=' in src else '='}size=640x360:rate=24"]
    if audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
    cmd += ["-t", str(seconds)]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-g", "12", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd.append(str(out))
    subprocess.run(cmd, check=True)


def _sony(clip_dir: Path, name: str, model: str, seconds: float, created: str, vf: str = "",
          src: str = "testsrc2", cap: str = "23.98p") -> None:
    _ff(clip_dir / f"{name}.MP4", seconds, vf, src=src)
    (clip_dir / f"{name}M01.XML").write_text(
        SONY_XML.format(frames=int(seconds * 24), created=created, model=model, cap=cap))


def make_dump(root: Path) -> Path:
    """Cria root/DUMP com: cartão FX30, zip de A7 IV, Fuji e áudio externo."""
    dump = root / "DUMP"
    fx = dump / "CARTAO_FX30" / "PRIVATE" / "M4ROOT" / "CLIP"
    # três tentativas do mesmo plano (a última deve ganhar bônus), um desfocado e um acidental
    _sony(fx, "C0001", "ILME-FX30", 6, "2026-11-20T10:00:00-03:00")
    _sony(fx, "C0002", "ILME-FX30", 9, "2026-11-20T10:00:30-03:00")
    _sony(fx, "C0003", "ILME-FX30", 10, "2026-11-20T10:01:10-03:00")
    _sony(fx, "C0004", "ILME-FX30", 8, "2026-11-20T11:00:00-03:00", vf="boxblur=12")
    _sony(fx, "C0005", "ILME-FX30", 1, "2026-11-20T12:00:00-03:00")
    _sony(fx, "C0006", "ILME-FX30", 5, "2026-11-20T13:00:00-03:00", cap="120p")
    (fx.parent / "MEDIAPRO.XML").write_text("<MediaProfile/>")
    (dump / "CARTAO_FX30" / ".DS_Store").write_text("lixo")

    # A7 IV chega zipado e com nomes que colidem com o cartão da FX30
    tmp = root / "_a7"
    a7 = tmp / "PRIVATE" / "M4ROOT" / "CLIP"
    _sony(a7, "C0001", "ILCE-7M4", 8, "2026-11-20T10:05:00-03:00")
    _sony(a7, "C0002", "ILCE-7M4", 6, "2026-11-20T15:00:00-03:00", src="color=c=black")
    with zipfile.ZipFile(dump / "A7IV_cartao.zip", "w") as zf:
        for f in sorted(tmp.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(tmp))
        zf.writestr("__MACOSX/._lixo", "x")

    _ff(dump / "fuji" / "DCIM" / "100_FUJI" / "DSCF0001.MOV", 7)
    wav = dump / "audio" / "ZOOM0001.WAV"
    wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "sine=frequency=220:sample_rate=48000", "-t", "5", str(wav)], check=True)
    return dump


def _encode(out: Path, seconds: float, size: str = "640x360", rate: int = 24, extra: list[str] = ()) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", f"testsrc2=size={size}:rate={rate}", "-t", str(seconds), *extra,
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "12", "-pix_fmt", "yuv420p",
                    str(out)], check=True)


def make_fuji_card(root: Path) -> Path:
    """Cartão Fuji X-H2S como o do teste 1: prefixo KAWE, FFDB, clipe de 1 s em resolução de foto."""
    card = root / "FUJI_CARD"
    (card / "FFDB").mkdir(parents=True, exist_ok=True)
    (card / "FFDB" / "FFDB_X_H2S_0001.db").write_bytes(b"fuji-db")
    dcim = card / "DCIM" / "100_FUJI"
    _encode(dcim / "KAWE0010.MOV", 6)
    _encode(dcim / "KAWE0066.MOV", 1, "3120x2080", 24)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "testsrc2=size=320x240", "-frames:v", "1", str(dcim / "KAWE0013.JPG")], check=True)
    (dcim / "KAWE0013.RAF").write_bytes(b"RAF-falso" * 100)
    (dcim / "KAWE0010 (1).MOV").write_bytes((dcim / "KAWE0010.MOV").read_bytes())  # download repetido
    return card


def make_hdr_sdr_pair(root: Path) -> Path:
    """Mesmo take em HLG 120 fps (iPhone) e reexportado em SDR 709 30 fps, como no ZANCA."""
    d = root / "ZANCA_ZIP"
    # setparams marca a cor nos quadros: o FFmpeg 9 ignora -color_trc quando o quadro já traz cor
    for name, rate, trc, prim, space in (("IMG_1639.MOV", 120, "arib-std-b67", "bt2020", "bt2020nc"),
                                         ("0ebbce82_download.mp4", 30, "bt709", "bt709", "bt709")):
        _encode(d / name, 4, "640x360", rate,
                ["-vf", f"setparams=color_trc={trc}:color_primaries={prim}:colorspace={space}",
                 "-color_trc", trc, "-color_primaries", prim, "-colorspace", space])
    return d


if __name__ == "__main__":
    dest = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    print(make_dump(dest))
