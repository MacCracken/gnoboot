#!/usr/bin/env python3
"""tests/trial_boot.py: a new kernel is tried once, and the old one comes back.

The contract is docs/standards/handoff-protocol.md section 9. This boots
build/BOOTX64.EFI under QEMU + OVMF with every combination of the four kernel
files, and with every half-finished state a power cut can leave.

Most cases start stub kernels built here: an ELF64 of a few KB that prints its
name and all 128 bytes of boot_info on COM1, then resets, hangs or triple
faults. So what started is reported by the kernel itself, not by gnoboot. The
`agnos` case uses a real kernel.

agnos confirms a trial by itself since 1.57.20, but only once a program from its
root file system has run, and these disks have none. So `confirm` below does it
from the host with mtools, step by step as the contract says. The `agnos` case
does check that the kernel read its flags, so it needs 1.57.20 or newer.

Usage:
  tests/trial_boot.py                     # everything
  tests/trial_boot.py torn refused        # only these cases
  tests/trial_boot.py --efi other.EFI     # another bootloader image
  AGNOS_KERNEL=/path/to/agnos tests/trial_boot.py

Requires what ovmf_smoke.sh requires, plus mdel, mren, mattrib, mdir (mtools) and
fsck.fat (dosfstools). The `lying-firmware` case also needs cyrius. Exits 77
("did not run", not a pass) when something is missing.
"""

import concurrent.futures
import hashlib
import itertools
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESP = 1048576                       # ESP offset in the disk image, as ovmf_smoke.sh
DISK_MB = 64
BOOT_LIMIT = int(os.environ.get("QEMU_TIMEOUT", "60"))
OVMF = [
    ("/usr/share/edk2-ovmf/x64/OVMF_CODE.4m.fd", "/usr/share/edk2-ovmf/x64/OVMF_VARS.4m.fd"),
    ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd"),
    ("/usr/share/OVMF/OVMF_CODE.fd", "/usr/share/OVMF/OVMF_VARS.fd"),
]
NAMES = ("agnos", "agnos.new", "agnos.try", "agnos.old")
# boot_info.flags. USUAL is on every boot here: fb_present and trial_capable.
USUAL, TRIAL, FALLBACK = 0x02 | 0x20, 0x08, 0x10


def skip(why):
    print(f"SKIP: {why}")
    sys.exit(77)


# --- stub kernels ------------------------------------------------------------

def assemble(parts):
    """bytes are themselves; '1:' defines label 1; ('b', 1) and ('d', 1) are an
    8-bit and a 32-bit offset to it."""
    labels, pos = {}, 0
    for p in parts:
        if isinstance(p, str):
            labels[p[:-1]] = pos
        else:
            pos += len(p) if isinstance(p, bytes) else {"b": 1, "d": 4}[p[0]]
    out = b""
    for p in parts:
        if isinstance(p, bytes):
            out += p
        elif isinstance(p, tuple):
            size = {"b": 1, "d": 4}[p[0]]
            out += struct.pack("<b" if size == 1 else "<i", labels[p[1]] - len(out) - size)
    return out


def stub(name, then="reset", pie=False):
    """A kernel that prints 'KERNEL <name> BI <boot_info as hex>' and then ..."""
    h = bytes.fromhex
    ending = {
        "reset": h("66baf90c b006 ee"),             # port 0xCF9 = 6
        "triple": [h("0f011d"), ("d", "idt"), h("cc")],    # lidt [zeros]; int3
        "hang": b"",
    }[then]
    code = assemble([
        h("fa fc 4989f8 488d35"), ("d", "msg"),     # cli; cld; mov r8, rdi; lea rsi, [msg]
        "text:", h("ac 84c0 74"), ("b", "dump"),    # lodsb; test al, al; jz dump
        h("e8"), ("d", "putc"), h("eb"), ("b", "text"),
        "dump:", h("4c89c6 bb80000000"),            # mov rsi, r8; mov ebx, 128
        "byte:", h("ac 88c4 c0e804 e8"), ("d", "hex"),     # lodsb; mov ah, al; shr al, 4; call hex
        h("88e0 240f e8"), ("d", "hex"),            # mov al, ah; and al, 15; call hex
        h("ffcb 75"), ("b", "byte"),                # dec ebx; jnz byte
        h("b00a e8"), ("d", "putc"),                # newline
        *(ending if isinstance(ending, list) else [ending]),
        "stop:", h("f4 eb"), ("b", "stop"),         # hlt; jmp stop
        "hex:", h("0430 3c39 76"), ("b", "putc"), h("0427"),
        "putc:", h("88c1 66bafd03"),                # mov cl, al; mov dx, 0x3FD
        "wait:", h("ec a820 74"), ("b", "wait"),    # in al, dx; test al, 0x20; jz wait
        h("66baf803 88c8 ee c3"),                   # mov dx, 0x3F8; mov al, cl; out dx, al; ret
        "idt:", bytes(10),
        "msg:", f"\r\nKERNEL {name} BI ".encode() + b"\0",
    ])
    # Filler that differs per kernel, so a mixed-up file cannot compare equal.
    filler = b"".join(hashlib.sha256(f"{name}{i}".encode()).digest() for i in range(200))
    body = code + filler
    entry_off = 64 + 56
    base = 0 if pie else 0x100000
    total = entry_off + len(body)
    head = b"\x7fELF\x02\x01\x01" + bytes(9) + struct.pack(
        "<HHIQQQIHHHHHH", 3 if pie else 2, 0x3E, 1, base + entry_off, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    ph = struct.pack("<IIQQQQQQ", 1, 7, 0, base, base, total, total + 0x2000, 0x1000)
    return head + ph + body


def truncated(kernel):
    return kernel[: len(kernel) // 2]


NOT_ELF = b"this is not a kernel\n" * 50


# --- the ESP -----------------------------------------------------------------

def sh(*cmd, ok=True):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       env={**os.environ, "MTOOLS_SKIP_CHECK": "1"})
    if ok and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}: {r.stdout.strip()}")
    return r


class Esp:
    """A disk image with one ESP."""

    def __init__(self, work, template, files=None):
        self.dir = tempfile.mkdtemp(dir=work)
        self.disk = os.path.join(self.dir, "disk.img")
        sh("cp", "--sparse=always", template, self.disk)
        self.boots = 0
        for name, data in (files or {}).items():
            self.put(name, data)

    def at(self):
        return f"{self.disk}@@{ESP}"

    def put(self, name, data):
        tmp = os.path.join(self.dir, "put")
        with open(tmp, "wb") as f:
            f.write(data)
        sh("mcopy", "-o", "-i", self.at(), tmp, f"::boot/{name}")

    def rename(self, a, b):
        sh("mren", "-i", self.at(), f"::boot/{a}", f"::boot/{b}")

    def delete(self, name):
        sh("mdel", "-i", self.at(), f"::boot/{name}")

    def names(self):
        return {e["name"] for e in self.entries()}

    def files(self):
        """The four kernel files as {name: bytes}."""
        out = {}
        for name in self.names() & set(NAMES):
            tmp = os.path.join(self.dir, "get")
            sh("mcopy", "-n", "-o", "-i", self.at(), f"::boot/{name}", tmp)
            with open(tmp, "rb") as f:
                out[name] = f.read()
        return out

    def copy(self, work):
        other = Esp.__new__(Esp)
        other.dir = tempfile.mkdtemp(dir=work)
        other.disk = os.path.join(other.dir, "disk.img")
        sh("cp", "--sparse=always", self.disk, other.disk)
        other.boots = 0
        return other

    def fsck(self):
        """Returns '' if fsck.fat finds nothing, or what it says. Its exit status is
        not enough: an orphaned long name is reported and still exits 0. A clean
        run prints its version and one line of totals."""
        part = os.path.join(self.dir, "esp.img")
        with open(self.disk, "rb") as f, open(part, "wb") as g:
            f.seek(ESP)
            g.write(f.read(self.esp_bytes()))
        r = sh("fsck.fat", "-n", part, ok=False)
        os.unlink(part)
        said = [l for l in r.stdout.replace(part, "esp").splitlines()
                if l and not re.match(r"fsck\.fat \d|esp: \d+ files, \d+/\d+ clusters$", l)]
        return "\n".join(said) if said or r.returncode == 0 else f"exit {r.returncode}"

    # A minimal FAT32 reader, for what mtools will not do.

    def esp_bytes(self):
        return struct.unpack("<I", self.read(32, 4))[0] * 512

    def read(self, off, n):
        with open(self.disk, "rb") as f:
            f.seek(ESP + off)
            return f.read(n)

    def write(self, off, data):
        with open(self.disk, "r+b") as f:
            f.seek(ESP + off)
            f.write(data)

    def geometry(self):
        b = self.read(0, 512)
        bps, spc, rsv, nfats = struct.unpack_from("<HBHB", b, 11)
        fatsz = struct.unpack_from("<I", b, 36)[0]
        data = (rsv + nfats * fatsz) * bps
        clusters = (struct.unpack_from("<I", b, 32)[0] * bps - data) // (spc * bps)
        return {"cluster": spc * bps, "fat": rsv * bps, "data": data, "clusters": clusters}

    def chain(self, c):
        g = self.geometry()
        while 2 <= c < 0x0FFFFFF8:
            yield g["data"] + (c - 2) * g["cluster"]
            c = struct.unpack("<I", self.read(g["fat"] + c * 4, 4))[0] & 0x0FFFFFFF

    def free_clusters(self):
        g = self.geometry()
        fat = self.read(g["fat"], (g["clusters"] + 2) * 4)
        return sum(1 for (v,) in struct.iter_unpack("<I", fat[8:]) if v & 0x0FFFFFFF == 0)

    def directory(self, first):
        """Entries of a directory: name, offset of the entry, first cluster."""
        size = self.geometry()["cluster"]
        for base in self.chain(first):
            raw = self.read(base, size)
            for i in range(0, size, 32):
                e = raw[i:i + 32]
                if e[0] == 0:
                    return
                if e[0] == 0xE5 or e[11] == 0x0F:
                    continue
                ext = e[8:11].decode("latin-1").rstrip().lower()
                yield {"name": e[:8].decode("latin-1").rstrip().lower() + ("." + ext if ext else ""),
                       "off": base + i,
                       "first": struct.unpack_from("<H", e, 26)[0] | struct.unpack_from("<H", e, 20)[0] << 16}

    def entries(self):
        root = struct.unpack("<I", self.read(44, 4))[0]
        boot = next(e for e in self.directory(root) if e["name"] == "boot")
        return [e for e in self.directory(boot["first"]) if not e["name"].startswith(".")]

    def entry(self, name):
        return next(e for e in self.entries() if e["name"] == name)


# --- QEMU --------------------------------------------------------------------

class Rig:
    def __init__(self, efi, work):
        self.work, self.efi = work, efi
        self.code, self.vars = next((p for p in OVMF if all(map(os.path.isfile, p))), (None, None))
        if not self.code:
            skip("OVMF firmware not found (tried Arch + Ubuntu paths)")
        self.template = self.make_template(efi)

    def make_template(self, efi):
        path = tempfile.mktemp(dir=self.work, suffix=".template")
        with open(path, "wb") as f:
            f.truncate(DISK_MB << 20)
        sh("parted", "-s", path, "mklabel", "gpt", "mkpart", "ESP", "fat32", "1MiB", "100%", "set", "1", "esp", "on")
        esp = f"{path}@@{ESP}"
        # -T: without it mformat runs the file system to the end of the image,
        # which is past the end of the partition.
        sh("mformat", "-i", esp, "-T", str((DISK_MB - 2) * 2048), "-h", "64", "-s", "32", "-F")
        for d in ("::EFI", "::EFI/BOOT", "::boot"):
            sh("mmd", "-i", esp, d)
        sh("mcopy", "-i", esp, efi, "::EFI/BOOT/BOOTX64.EFI")
        return path

    def esp(self, **files):
        """new=..., try_=..., old=..., agnos=..."""
        names = {"agnos": "agnos", "new": "agnos.new", "try_": "agnos.try", "old": "agnos.old"}
        return Esp(self.work, self.template, {names[k]: v for k, v in files.items() if v is not None})

    def boot(self, esp, until=None, disk="nvme", reboot=False, cpu="max", limit=None):
        """Boot until the kernel resets the machine, `until` is on the serial
        line, or the time is up. Killing QEMU is the power cut. Returns the text.

        The default is NVMe, the disk AGNOS runs from. It is not only a disk: the
        firmware's NVMe driver keeps working in the background, and before 0.10.0
        that made ExitBootServices refuse in about half of the fallback boots.
        On IDE the same boots never failed."""
        esp.boots += 1
        log = os.path.join(esp.dir, f"serial.{esp.boots}")
        vars_ = os.path.join(esp.dir, "vars.fd")
        if not os.path.exists(vars_):
            shutil.copyfile(self.vars, vars_)
        raw = ["-drive", f"if=none,id=d,file={esp.disk},format=raw"]
        drive = {
            "nvme": [*raw, "-device", "nvme,drive=d,serial=gnoboot"],
            "ide": [*raw, "-device", "ide-hd,drive=d"],
            "usb": [*raw, "-device", "qemu-xhci", "-device", "usb-storage,drive=d"],
            "virtio": [*raw, "-device", "virtio-blk-pci,drive=d"],
            "read-only": ["-drive", f"if=none,id=d,file={esp.disk},format=raw,readonly=on",
                          "-device", "virtio-blk-pci,drive=d"],
            # Every write fails with EIO, every read works: a worn-out stick.
            "write-error": ["-blockdev", "driver=raw,node-name=d,file.driver=blkdebug,file.image.driver=file,"
                            f"file.image.filename={esp.disk},file.inject-error.0.event=none,"
                            "file.inject-error.0.iotype=write,file.inject-error.0.errno=5",
                            "-device", "ide-hd,drive=d,werror=report,rerror=report"],
        }[disk]
        with open(log, "wb") as out, open(log + ".err", "wb") as err:
            q = subprocess.Popen(
                ["qemu-system-x86_64", "-machine", "q35", "-m", "256M", "-cpu", cpu,
                 "-drive", f"if=pflash,format=raw,readonly=on,file={self.code}",
                 "-drive", f"if=pflash,format=raw,file={vars_}", *drive,
                 "-serial", "stdio", "-display", "none", "-monitor", "none",
                 *([] if reboot else ["-no-reboot"])],
                stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        end = time.time() + (limit or BOOT_LIMIT)
        stop = re.compile(until or r"KERNEL \S+ BI [0-9a-f]{256}|there is no kernel to load")
        text = ""
        while time.time() < end:
            done = q.poll() is not None
            with open(log, "rb") as f:
                text = f.read().decode("latin-1")
            if done or stop.search(text):
                break
            time.sleep(0.1)
        if q.poll() is None:
            q.kill()
        q.wait()
        with open(log, "rb") as f:
            text = f.read().decode("latin-1")
        if "Could not" in text or (q.returncode == 1 and not text):
            with open(log + ".err") as f:
                raise RuntimeError("qemu: " + f.read())
        return text


def started(text):
    """Every stub kernel that started, as [(name, boot_info bytes)]."""
    return [(n, bytes.fromhex(h)) for n, h in re.findall(r"KERNEL (\S+) BI ([0-9a-f]{256})", text)]


def flags(bi):
    return struct.unpack_from("<I", bi, 0x0C)[0]


# --- checks ------------------------------------------------------------------

class Failed(Exception):
    pass


def check(cond, what, text=""):
    if not cond:
        raise Failed(what + ("\n" + "\n".join("      | " + l for l in visible(text)) if text else ""))


def visible(text):
    plain = re.sub(r"\x1b\[[0-9;=?]*[A-Za-z]", "", text)
    return [l for l in plain.replace("\r", "\n").split("\n") if "gnoboot" in l or "KERNEL" in l]


def expect_kernel(text, name, fl, says=()):
    """Exactly one kernel started, it is `name`, and its flags are `fl`."""
    runs = started(text)
    check([r[0] for r in runs] == [name], f"expected kernel {name}, got {[r[0] for r in runs]}", text)
    bi = runs[0][1]
    check(struct.unpack_from("<III", bi) == (0x41474E4F, 2, 0x80), "boot_info identity changed", text)
    check(flags(bi) == fl, f"expected flags {fl:#x}, got {flags(bi):#x}", text)
    for s in says:
        check(s in text, f"not said: {s!r}", text)


def expect_files(esp, **files):
    names = {"agnos": "agnos", "new": "agnos.new", "try_": "agnos.try", "old": "agnos.old"}
    want = {names[k]: v for k, v in files.items() if v is not None}
    got = esp.files()
    check(got == want, f"expected files {sorted(want)}, got {sorted(got)}"
          + ("" if set(got) != set(want) else " with other contents"))


def expect_clean(esp):
    said = esp.fsck()
    check(said == "", "fsck.fat: " + said)


# --- the contract's kernel half, from the host -------------------------------

def confirm(esp, fl):
    """Section 9, "Confirming". A generator: the disk is in an in-between state
    at every yield, which is where a power cut can land."""
    have = esp.names()
    if fl & FALLBACK:
        if "agnos" in have:
            esp.delete("agnos")
            yield "agnos deleted"
    else:
        if "agnos.old" in have:
            esp.delete("agnos.old")
            yield "agnos.old deleted"
        esp.rename("agnos", "agnos.old")
        yield "agnos renamed to agnos.old"
    esp.rename("agnos.try", "agnos")
    yield "confirmed"


# --- cases -------------------------------------------------------------------
# Each is a generator of (label, function), run in parallel.

A, B, C, Z = stub("A"), stub("B"), stub("C"), stub("Z")
LOAD = "gnoboot: loading \\boot\\"


def case_ordinary(rig):
    """Only \\boot\\agnos on the ESP: as before."""
    def run():
        e = rig.esp(agnos=A)
        text = rig.boot(e)
        expect_kernel(text, "A", USUAL, [LOAD + "agnos\r\n", "handing off to kernel"])
        for s in ("agnos.", "fail", "trial"):
            check(s not in text, f"an ordinary boot says {s!r}", text)
        expect_files(e, agnos=A)
        expect_clean(e)
    yield "only agnos", run


def case_states(rig):
    """Every combination of the four files: good, refused, absent."""
    kinds = {"-": lambda k: None, "good": lambda k: k, "truncated": truncated, "not-elf": lambda k: NOT_ELF}

    def run(a, n, t, o):
        e = rig.esp(agnos=kinds[a](A), new=kinds[n](B), try_=kinds[t](C), old=kinds[o](Z))
        before = e.files()
        text = rig.boot(e)
        # Worked out here from the contract, not copied from gnoboot.
        fl = USUAL if a == "good" else USUAL | FALLBACK
        back = "A" if a == "good" else "Z" if o == "good" else None
        trial = t == "-" and n == "good"
        if trial:
            expect_kernel(text, "B", fl | TRIAL, [LOAD + "agnos.try"])
            before["agnos.try"] = before.pop("agnos.new")
        elif back:
            expect_kernel(text, back, fl, [LOAD + ("agnos\r\n" if back == "A" else "agnos.old")])
        else:
            check(started(text) == [], f"nothing should start, got {started(text)}", text)
            check("there is no kernel to load" in text, "no message", text)
        if t != "-":
            check("did not confirm" in text, "does not mention the earlier trial", text)
        check(e.files() == before, f"files changed: {sorted(before)} -> {sorted(e.files())}")
        expect_clean(e)

    for a, n, o in itertools.product(("good", "-", "truncated"), ("-", "good", "truncated", "not-elf"), ("-", "good", "not-elf")):
        for t in ("-", "good"):
            yield f"agnos={a} new={n} try={t} old={o}", lambda a=a, n=n, t=t, o=o: run(a, n, t, o)


def case_confirmed(rig):
    """A good candidate is tried, confirmed, and is then the default. Twice."""
    def run():
        e = rig.esp(agnos=A, new=B)
        text = rig.boot(e)
        expect_kernel(text, "B", USUAL | TRIAL, ["recording the trial", LOAD + "agnos.try"])
        expect_files(e, agnos=A, try_=B)
        expect_clean(e)
        list(confirm(e, flags(started(text)[0][1])))
        expect_files(e, agnos=B, old=A)
        expect_kernel(rig.boot(e), "B", USUAL)
        e.put("agnos.new", C)
        text = rig.boot(e)
        expect_kernel(text, "C", USUAL | TRIAL)
        list(confirm(e, flags(started(text)[0][1])))
        expect_files(e, agnos=C, old=B)
        expect_kernel(rig.boot(e), "C", USUAL)
        expect_clean(e)
    yield "tried, confirmed, default", run


def case_unconfirmed(rig):
    """A candidate that never confirms is started once."""
    def power_cycle(then):
        e = rig.esp(agnos=A, new=stub("H", then))
        expect_kernel(rig.boot(e), "H", USUAL | TRIAL)
        for _ in range(2):
            expect_kernel(rig.boot(e), "A", USUAL, ["did not confirm"])
        expect_files(e, agnos=A, try_=stub("H", then))
        expect_clean(e)

    def no_help():
        # One QEMU process: the candidate triple faults and the machine resets.
        e = rig.esp(agnos=stub("A", "hang"), new=stub("T", "triple"))
        text = rig.boot(e, until=r"KERNEL A BI [0-9a-f]{256}", reboot=True)
        runs = [(n, flags(b)) for n, b in started(text)]
        check(runs == [("T", USUAL | TRIAL), ("A", USUAL)], f"expected T then A, got {runs}", text)
        expect_clean(e)

    yield "hangs, then power cycles", lambda: power_cycle("hang")
    yield "resets, then boots", lambda: power_cycle("reset")
    yield "faults, machine recovers alone", no_help


def case_disks(rig):
    """The same trial and fallback from each kind of disk. The other cases use
    NVMe. The fallback is booted several times, because a firmware that changes
    the memory map at the last moment does not do it every time."""
    def run(disk):
        e = rig.esp(agnos=A, new=B)
        expect_kernel(rig.boot(e, disk=disk), "B", USUAL | TRIAL)
        for _ in range(6):
            expect_kernel(rig.boot(e, disk=disk), "A", USUAL, ["did not confirm"])
        expect_files(e, agnos=A, try_=B)
        expect_clean(e)
    for disk in ("nvme", "usb", "ide", "virtio"):
        yield disk, lambda disk=disk: run(disk)


def case_confirm_cut(rig):
    """Power cut between any two steps of a confirm."""
    def run(start, upto):
        e = rig.esp(**start)
        text = rig.boot(e)
        back = "A" if start.get("agnos") == A else "Z"
        names = [r[0] for r in started(text)]
        check(names == ["B"], f"trial did not start: {names}", text)
        steps = confirm(e, flags(started(text)[0][1]))
        label = "nothing done"
        for _ in range(upto):
            label = next(steps)
        text = rig.boot(e)
        runs = [r[0] for r in started(text)]
        want = "B" if label == "confirmed" else back
        check(runs == [want], f"cut after {label!r}: expected {want}, got {runs}", text)
        expect_clean(e)

    for label, start, steps in (
        ("agnos + old", dict(agnos=A, new=B, old=Z), 3),
        ("agnos", dict(agnos=A, new=B), 2),
        ("old only", dict(new=B, old=Z), 1),
        ("damaged agnos + old", dict(agnos=truncated(A), new=B, old=Z), 2),
    ):
        for n in range(steps + 1):
            yield f"{label}, {n} of {steps} steps", lambda start=start, n=n: run(start, n)


def case_torn(rig):
    """Power cut inside gnoboot's own rename. Every subset of the sectors the
    rename changed is a disk some cut could leave."""
    def layout(kind):
        e = rig.esp(agnos=A)
        if kind != "one sector":
            # 512-byte clusters, 16 entries each. Put agnos.new in slot 15, so
            # the new name lands in another sector.
            for i in range(12):
                e.put(f"f{i:02}", b"")
        e.put("agnos.new", B)
        if kind == "two sectors":
            e.put("g00", b"")
        return e

    NEW, TRY = ("agnos.new",), ("agnos.try",)
    BOTH, NEITHER = NEW + TRY, ()

    def run(kind, states):
        e = layout(kind)
        before = e.read(0, e.esp_bytes())
        expect_kernel(rig.boot(e), "B", USUAL | TRIAL)
        expect_clean(e)
        after = e.read(0, e.esp_bytes())
        changed = [s for s in range(0, len(before), 512) if before[s:s + 512] != after[s:s + 512]]
        # Nothing reads the FSInfo sector, the second FAT or the date of \boot
        # itself on the way to a kernel, so by default only the first FAT and
        # the sectors of \boot are varied. TORN_ALL=1 varies everything, which
        # takes minutes for the growing directory.
        g = e.geometry()
        fat2 = g["fat"] + (g["data"] - g["fat"]) // 2
        root = next(e.chain(struct.unpack("<I", e.read(44, 4))[0]))
        if not os.environ.get("TORN_ALL"):
            changed = [s for s in changed if g["fat"] <= s < fat2 or (s >= g["data"] and s != root)]
        seen = set()
        for pick in itertools.product((0, 1), repeat=len(changed)):
            t = e.copy(rig.work)
            t.write(0, before)
            for s, p in zip(changed, pick):
                if p:
                    t.write(s, after[s:s + 512])
            names = tuple(sorted(t.names() & {"agnos.new", "agnos.try"}))
            damage = t.fsck()
            want, fl = ("B", USUAL | TRIAL) if names == NEW else ("A", USUAL)
            expect_kernel(rig.boot(t), want, fl)
            # And the kernel that just ran is not started a second time.
            expect_kernel(rig.boot(t), "A", USUAL)
            # The cut did the damage, if any. gnoboot must not add to it.
            if not damage:
                expect_clean(t)
            seen.add(names)
            shutil.rmtree(t.dir)
        check(seen == set(states), f"expected the states {sorted(states)}, got {sorted(seen)}")

    yield "both names in one sector", lambda: run("one sector", (NEW, TRY))
    yield "names in two sectors", lambda: run("two sectors", (NEW, TRY, BOTH, NEITHER))
    yield "directory has to grow", lambda: run("grow", (NEW, TRY, BOTH, NEITHER))


def case_refused(rig):
    """If the trial cannot be recorded, it does not happen, and the old kernel
    starts in the same boot."""
    said = ["could not be recorded", LOAD + "agnos\r\n"]

    def media(disk):
        e = rig.esp(agnos=A, new=B)
        expect_kernel(rig.boot(e, disk=disk), "A", USUAL, said)
        expect_files(e, agnos=A, new=B)
        expect_clean(e)

    def read_only_file():
        e = rig.esp(agnos=A, new=B)
        sh("mattrib", "+r", "-i", e.at(), "::boot/agnos.new")
        expect_kernel(rig.boot(e), "A", USUAL, said)
        expect_files(e, agnos=A, new=B)
        expect_clean(e)

    def full(full_directory):
        e = rig.esp(agnos=A, new=B)
        if full_directory:
            for i in range(12):
                e.put(f"f{i:02}", b"")
        n = e.free_clusters()
        with open(os.path.join(e.dir, "fill"), "wb") as f:
            f.truncate(n * e.geometry()["cluster"])
        sh("mcopy", "-i", e.at(), f.name, "::EFI/fill")
        check(e.free_clusters() == 0, "the ESP is not full")
        if not full_directory:
            expect_kernel(rig.boot(e), "B", USUAL | TRIAL)
            expect_files(e, agnos=A, try_=B)
            expect_clean(e)
        else:
            # EDK2 drops the old name before it finds there is no room for the
            # new one. The candidate is lost. What counts is that the old kernel
            # starts, now and on the next boot.
            expect_kernel(rig.boot(e), "A", USUAL, said)
            check("agnos.try" not in e.names(), "a refused trial was recorded")
            expect_kernel(rig.boot(e), "A", USUAL)

    def no_leftovers():
        # The refused candidate is a PIE, so it sets kaslr_no_entropy on a CPU
        # without RDRAND. The ET_EXEC kernel that starts instead must not say so.
        e = rig.esp(agnos=A, new=stub("P", pie=True))
        text = rig.boot(e, cpu="qemu64")
        expect_kernel(text, "P", USUAL | TRIAL | 0x04)
        e = rig.esp(agnos=A, new=stub("P", pie=True))
        sh("mattrib", "+r", "-i", e.at(), "::boot/agnos.new")
        expect_kernel(rig.boot(e, cpu="qemu64"), "A", USUAL, said)

    yield "read-only media", lambda: media("read-only")
    yield "every write fails", lambda: media("write-error")
    yield "read-only file", read_only_file
    yield "full ESP", lambda: full(False)
    yield "full ESP and full directory", lambda: full(True)
    yield "flags of the refused kernel do not leak", no_leftovers


def case_agnos_dates(rig):
    """A file written by agnos has a zero date, which EDK2 refuses to write back."""
    def run():
        e = rig.esp(agnos=A, new=B)
        off = e.entry("agnos.new")["off"]
        raw = bytearray(e.read(off, 32))
        raw[13:20] = bytes(7)           # creation time and date, access date
        raw[22:26] = bytes(4)           # write time and date
        e.write(off, bytes(raw))
        expect_kernel(rig.boot(e), "B", USUAL | TRIAL)
        expect_files(e, agnos=A, try_=B)
        expect_clean(e)
    yield "zero dates", run


def case_lying_firmware(rig):
    """The firmware reports a rename it did not do. Built from a copy of the
    source with the SetInfo call replaced by success."""
    def run():
        if not shutil.which("cyrius"):
            skip("cyrius not in PATH")
        v = tempfile.mkdtemp(dir=rig.work)
        for p in ("src", "lib"):
            shutil.copytree(os.path.join(ROOT, p), os.path.join(v, p))
        for p in ("cyrius.cyml", "VERSION"):
            shutil.copy(os.path.join(ROOT, p), v)
        src = os.path.join(v, "src", "main.cyr")
        with open(src, encoding="utf-8") as f:
            s = f.read()
        call = "    if (fncall4(load64(fh + 0x48), fh, &file_info_guid, 0x50 + 20, &finfo) != 0) { return 0; }\n"
        check(s.count(call) == 1, "the edit does not apply: has the SetInfo call changed?")
        with open(src, "w", encoding="utf-8") as f:
            f.write(s.replace(call, ""))
        os.mkdir(os.path.join(v, "build"))
        r = subprocess.run(["cyrius", "build", "src/main.cyr", "build/BOOTX64.EFI"], cwd=v,
                           env={**os.environ, "CYRIUS_TARGET_EFI": "1"}, capture_output=True, text=True)
        check(r.returncode == 0, "the modified copy did not build: " + r.stdout[-400:])
        e = Esp(rig.work, rig.make_template(os.path.join(v, "build", "BOOTX64.EFI")),
                {"agnos": A, "agnos.new": B})
        expect_kernel(rig.boot(e), "A", USUAL, ["could not be recorded"])
        expect_files(e, agnos=A, new=B)
    yield "rename reported, not done", run


def case_agnos(rig):
    """The real kernel as both the default and the candidate."""
    path = os.environ.get("AGNOS_KERNEL", os.path.join(ROOT, "..", "agnos", "build", "agnos"))
    if not os.path.isfile(path):
        skip(f"no agnos kernel at {path}")
    with open(path, "rb") as f:
        kernel = f.read()
    banner = re.search(rb"AGNOS kernel v\d+\.\d+\.\d+", kernel)
    if not banner:
        skip(f"no version banner in {path}")
    # Same length, same code: only the version the kernel prints is different.
    new_banner = banner.group()[:-2] + b"N1"
    new = kernel.replace(banner.group(), new_banner)
    # The entry point of a real kernel, replaced by cli; hlt; jmp.
    entry, phoff = struct.unpack_from("<QQ", kernel, 24)
    off, _, pa = struct.unpack_from("<QQQ", kernel, phoff + 8)
    dead = bytearray(kernel)
    dead[off + entry - pa:off + entry - pa + 4] = b"\xfa\xf4\xeb\xfd"
    dead = bytes(dead)
    old_s, new_s = banner.group().decode(), new_banner.decode()

    def good():
        e = rig.esp(agnos=kernel, new=new)
        text = rig.boot(e, until="Launching kybernet", limit=BOOT_LIMIT * 2)
        check(new_s in text and "Launching kybernet" in text, "the new agnos did not come up", text)
        check("a new kernel on its one trial" in text, "agnos does not say that it is on trial", text)
        expect_files(e, agnos=kernel, try_=new)
        list(confirm(e, USUAL | TRIAL))
        text = rig.boot(e, until="Launching kybernet", limit=BOOT_LIMIT * 2)
        check(new_s in text and old_s not in text, "the confirmed agnos is not the default", text)
        check("trial" not in text, "a confirmed kernel is still on trial", text)
        expect_clean(e)

    def hangs():
        e = rig.esp(agnos=kernel, new=dead)
        text = rig.boot(e, until="handing off to kernel", limit=BOOT_LIMIT)
        time.sleep(1)
        check(LOAD + "agnos.try" in text and "AGNOS kernel" not in text, "the dead kernel was not tried", text)
        text = rig.boot(e, until="Launching kybernet", limit=BOOT_LIMIT * 2)
        check(old_s in text and "Launching kybernet" in text, "the old agnos did not come back", text)
        expect_clean(e)

    yield "good candidate, confirmed", good
    yield "candidate hangs at entry", hangs


CASES = {n[5:].replace("_", "-"): f for n, f in list(globals().items()) if n.startswith("case_")}


def main(argv):
    efi = os.path.join(ROOT, "build", "BOOTX64.EFI")
    if "--efi" in argv:
        i = argv.index("--efi")
        efi = os.path.abspath(argv[i + 1])
        del argv[i:i + 2]
    for a in argv:
        if a not in CASES:
            sys.exit(f"no case {a!r}; there are: {' '.join(CASES)}")
    for tool in ("qemu-system-x86_64", "parted", "mformat", "mmd", "mcopy", "mdel", "mren", "mattrib", "fsck.fat"):
        if not shutil.which(tool):
            skip(f"{tool} not in PATH")
    if not os.path.isfile(efi):
        sys.exit(f"ERROR: {efi} not found; run `CYRIUS_TARGET_EFI=1 cyrius build src/main.cyr build/BOOTX64.EFI` first")

    def one(run):
        t = time.time()
        try:
            run()
            return None, time.time() - t
        except Failed as x:
            return str(x), time.time() - t
        except Exception as x:          # a tool that failed fails its case, not the run
            return f"{type(x).__name__}: {x}", time.time() - t

    failed = total = 0
    with tempfile.TemporaryDirectory(prefix="gnoboot-trial.") as work:
        rig = Rig(efi, work)
        print(f"trial-boot gate: {efi}")
        with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("JOBS", os.cpu_count() or 2))) as pool:
            jobs = [(c, label, pool.submit(one, run)) for c in (argv or CASES) for label, run in CASES[c](rig)]
            for c, label, job in jobs:
                why, took = job.result()
                total += 1
                failed += why is not None
                print(f"  {'FAIL' if why else 'PASS'}  {c}: {label}  ({took:.0f}s)", flush=True)
                if why:
                    print("    " + why, flush=True)
    print(f"trial-boot gate: {total - failed} passed, {failed} failed")
    print(f"trial-boot gate: {'FAIL' if failed else 'PASS'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
