# gnoboot

Sovereign Cyrius-native UEFI bootloader for AGNOS. Replaces GRUB on
the boot path. Loads the AGNOS kernel from the ESP, builds a sovereign
boot-info struct, calls `ExitBootServices`, jumps to kernel entry.

Brought forward to MVP-critical 2026-05-13 after GRUB's multiboot2-EFI
relocator was found to write to its own `.text` and fault under
modern strict-W^X UEFI (see `agnosticos/docs/development/iron-nuc-zen-log.md`
§ *Diagnosis 2*). The AGNOS sovereignty pattern (cyrius replaced
gcc/clang/llvm; agnos replaced Linux) eats GRUB next.

## Status

Pre-1.0. The current version, its gates and what has run on real hardware
are in [`docs/development/state.md`](docs/development/state.md), and what is
left before 1.0 is in [`docs/development/roadmap.md`](docs/development/roadmap.md).

What it does, in order:

1. Loads `\boot\initramfs` and `\boot\cmdline` from the ESP, if they are there.
2. Chooses a kernel: `\boot\agnos`, a new one at `\boot\agnos.new` that is
   tried once, or `\boot\agnos.old` when the default is missing or damaged.
3. Checks the ELF64 file, loads every segment, and slides a PIE kernel to a
   random base.
4. Picks the largest RGB or BGR display mode, finds the ACPI RSDP, and fills
   the boot-info struct.
5. Takes the memory map, calls `ExitBootServices`, and jumps to the kernel with
   `RDI = &boot_info`.

## Build

```sh
CYRIUS_TARGET_EFI=1 cyrius build src/main.cyr build/BOOTX64.EFI
```

`CYRIUS_TARGET_EFI=1` selects the UEFI Application emit mode added in
cyrius 5.11.49 — PE32+ with `Subsystem = 0x0A (IMAGE_SUBSYSTEM_EFI_APPLICATION)`,
no Win32 import table, populated `.reloc`, NX_COMPAT, RELOCS_STRIPPED
cleared.

## Test

```sh
tests/ovmf_smoke.sh
```

Builds a 64MB GPT disk with an ESP at 1MiB offset, copies
`build/BOOTX64.EFI` to `\EFI\BOOT\BOOTX64.EFI` on that ESP, boots under
QEMU + OVMF, and greps for the expected banner on the firmware ConOut
serial. Prints SKIP and exits 77, which is not a pass, if
`qemu-system-x86_64`, `parted`, `mtools` or `edk2-ovmf` is not installed.
The other gates are listed in
[`docs/development/state.md`](docs/development/state.md) § Tests.

## Architecture

UEFI firmware loads `\EFI\BOOT\BOOTX64.EFI` (= gnoboot) directly — no
GRUB on the boot path. Entry contract (MS x64 ABI):

| Register | Value |
|----------|-------|
| RCX      | `EFI_HANDLE ImageHandle` |
| RDX      | `EFI_SYSTEM_TABLE *SystemTable` |
| RSP      | firmware-provided stack |
| (return) | `EFI_STATUS` in RAX |

Cyrius emits a jump at `.text+0` to a landing that saves RCX and RDX and
calls `efi_main(handle, st)`.

Handoff to the AGNOS kernel uses a sovereign boot-info struct (magic
`0x41474E4F = 'AGNO'`, pointer in `RDI` per SysV ABI). Versioned, flat, every
field at a fixed offset: initramfs, cmdline, memmap pointer, ACPI RSDP, UEFI
SystemTable for post-EBS runtime services, framebuffer, kernel base. Spec:
[`docs/standards/handoff-protocol.md`](docs/standards/handoff-protocol.md).

## License

GPL-3.0-only — matches the AGNOS family.

## Related

- [cyrius](https://github.com/MacCracken/cyrius) — sovereign systems language; UEFI emit mode in 5.11.49
- [agnos](https://github.com/MacCracken/agnos) — AGNOS kernel (ELF64, gnoboot reads this)
- [agnosticos](https://github.com/MacCracken/agnosticos) — AGNOS genesis repo (docs, install scripts, iron-boot test log)
