# Changelog

All notable changes to gnoboot will be documented here.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.10.1] — 2026-12-24

gnoboot moves to cyrius 6.7.24. The handoff contract does not change, and the source differs from 0.10.0
only in the version digit of the banner and in comments. The image does change, because the new compiler
writes it differently.

### Changed

- **The pinned cyrius is 6.7.24** (was 6.7.18), and the image shrinks from 27,648 to 20,992 bytes. The
  code takes 17,408 bytes of the file instead of 21,504, and the variables 1,536 instead of 4,096.
- **The firmware now clears part of gnoboot's memory.** The last 2,304 bytes of variables all start at
  zero, and they are no longer stored in the file. PE/COFF makes the loader fill them with zeros. OVMF
  does, tested with the memory filled with `0xAF` before the firmware ran. **This has not run on iron.**
- **The boot gates use the released agnos 1.58.2** (was 1.57.14). It is the first kernel they boot that
  reads the three trial `flags` bits, so `tests/trial_boot.py` now also checks that a real agnos says it
  is on trial. That check needs agnos 1.57.20 or newer.
- `cyrius.lock` is tracked, and CI starts with `cyrius deps --locked`. It fails when `lib/` or the lock is
  not what the pinned toolchain gives.

### Fixed

- **`stdlib = ["fnptr"]` is declared again.** It was commented out at 0.7.3, because a cyrius fault made
  every build fail with it. cyrius 6.7.22 fixed that. The image is the same with and without the line, and
  `lib/` can be updated with a plain `cyrius lib sync` again.
- **A failed download of the cyrius installer stops the workflow there.** Both workflows piped it into
  `sh`, and an empty script succeeds. They now download it first and then run it.
- `tests/kaslr.sh` ignored `QEMU_TIMEOUT` for its boot without `RDRAND` and always waited 20 seconds, which
  a loaded host does not make. It now uses the variable; the default is still 20.

### Documentation

- **Erratum E2 is closed.** agnos read `struct_size` with the `flags` next to it, so its length check did
  nothing. agnos 1.57.20 fixed that. Given a `struct_size` of 112, agnos 1.57.14 accepts the struct and
  1.58.2 refuses it, as the contract says.
- The contract's list of what agnos reads (`docs/standards/handoff-protocol.md` § 8) describes agnos
  1.58.2; it described 1.56.52. § 9 says that agnos has its half of the trial boot since 1.57.20.
- The trial-boot issue, the roadmap and `state.md` say that 0.10.0 is released and what is left: `ark`
  does not install kernels yet, and none of this has run on iron.
- The README described 0.1.0. It, the getting-started guide and one architecture note are corrected.

### Verified

Under OVMF only. **Not run on iron.**

- Every CI step passes with agnos 1.58.2: the lock check, the build, the structural gate, OVMF smoke,
  `malformed_kernel.sh` **18/18**, `multi_ptload.sh`, `pre_ebs.sh` and `trial_boot.py` **106/106**. The
  boot gates were run first on the 0.10.0 source with cyrius 6.7.18 and agnos 1.57.14, with the same
  counts.
- `kaslr.sh` passes, and `multi_ptload.sh` passes on a PIE kernel, both with a kernel built from agnos's
  current source. `cyrius test`, `bench` and `fuzz` pass.
- The new check in `trial_boot.py` fails with agnos 1.57.14, which does not read the flag.
- `cyrius deps --locked` fails on an edited `lib/fnptr.cyr`, on a pin moved without its library, and with
  no lock.
- Disassembled: the entry, the two `RDRAND` helpers and the handoff. Nothing between `mov rdi,rax` and
  `jmp rax` writes RDI.

## [0.10.0] — 2026-12-11

A new kernel is tried once, and the old one comes back unless the new one confirms that it came up.
This is gnoboot's half of
[one kernel path and no way back](docs/development/issues/2026-12-10-one-kernel-path-and-no-way-back.md).
It needs an agnos that does its half, which is built for 1.57.20: with an older agnos a new kernel is
tried once and then set aside, even if it works. Magic, struct version, `struct_size` and every `boot_info` offset
are unchanged.

### Fixed

- **gnoboot gave up when `ExitBootServices` refused, and the machine did not boot.** The firmware may
  change the memory map between `GetMemoryMap` and `ExitBootServices`, and UEFI 2.10 § 7.4.6 then says
  to call both again. gnoboot printed `fail @ EBS` and stopped instead. It now asks again, up to eight
  times. **0.9.0 has this too**, and it depends on what the firmware's memory pool looks like, so small
  differences decide it. Measured under OVMF from an NVMe disk: 0.9.0 failed 111 of 240 boots with an
  initramfs and a cmdline on the ESP, and none of 100 without them. This release without the retry
  failed 173 of 300 fallback boots, and 293 of 300 on a loaded host. With it, 600 of 600 boot. From a
  virtio disk 100 of 100 failed without it. No IDE or USB boot failed, and every gate used IDE, which
  is why none of them had seen it.

### Added

- **Trial boots.** gnoboot starts `\boot\agnos.new` once. It first renames the file to
  `\boot\agnos.try`, and it never starts a file with that name, so a kernel that hangs or resets is
  followed by the old one. If the rename cannot be shown to have worked, the new kernel is not
  started. The contract is `docs/standards/handoff-protocol.md` § 9, and the reasons are in ADR 0002.
- **`\boot\agnos.old` as a second chance.** It is loaded when `\boot\agnos` is missing or fails the
  checks. Before, that stopped the boot.
- **Three `flags` bits:** bit 3 `kernel_trial`, bit 4 `kernel_fallback` and bit 5 `trial_capable`. They
  were reserved, and a consumer already had to ignore bits it does not know. **Bit 5 is set on every
  boot**, so `flags` now reads `0x22` where 0.9.0 gave `0x02`. It tells an installer that this gnoboot
  will look at `\boot\agnos.new`; 0.9.0 and older do not, and say nothing.
- **gnoboot says which file it is loading, and why** if it is not the ordinary one. In that case the
  lines stay on screen for two seconds before the kernel starts.
- **`tests/trial_boot.py`**, in CI: 106 cases under OVMF, from an NVMe disk except where a case says
  otherwise.
- **Two cases in `tests/pre_ebs.sh`:** a memory map that changes three times before
  `ExitBootServices`, and one that changes every time.

### Changed

- **The kernel file is read whole, checked in memory, and copied into place.** It used to be read one
  segment at a time. This happens on every boot. It is needed because EDK2's FAT driver will not read
  from a volume after a write to it has failed, so the kernel to go back to must be in memory before
  the rename. The buffer is freed before the memory map is taken. **This has not run on iron.**
- `\boot\initramfs` and `\boot\cmdline` are read before the kernel instead of after, for the same
  reason.
- **An ordinary boot prints one more line**, `gnoboot: loading \boot\agnos`.
- Failure code `LD` is gone, because there is no separate segment read. A kernel file over 1 GiB now
  fails at `SZ`.
- The image grew from 22,016 to 27,648 bytes.

### Verified

Under OVMF only. **Not run on iron**; the issue lists what a burn has to check.

- `tests/trial_boot.py` **106/106** with agnos 1.57.14 and again with 1.57.19. `fsck.fat` finds
  nothing wrong after a boot that started from a clean ESP, with one exception: when the ESP and its
  directory are both full, EDK2 loses the candidate's name and leaves its clusters behind.
- The same suite against the 0.9.0 image: 105 of 106 fail. The last one builds its own bootloader
  and ignores the image. Without the `ExitBootServices` retry, 30 fail. Seventeen copies of the
  source with one other rule broken in each were run before the retry and the last four cases were
  added: every copy failed, and each of the 102 cases then failed for at least one of them.
- The disk writes were logged under QEMU. An ordinary boot writes nothing. A trial boot writes two
  sectors and flushes the device, before the kernel starts.
- The agnosticos disk image (agnos 1.57.19, NVMe) went through a trial, a confirm done from the host,
  the new default, a candidate that hangs at entry, and back, reaching the `agnsh` prompt each time a
  working kernel was due.
- Existing gates pass as they did in a baseline taken first: structural, OVMF smoke,
  `malformed_kernel.sh` **18/18**, `multi_ptload.sh`, `pre_ebs.sh`, `cyrius test`, `bench` and `fuzz`.
  `kaslr.sh` and `multi_ptload.sh` on a PIE kernel pass too; those two had no baseline run. Every CI
  step also passes in an Ubuntu 24.04 container held to 4 CPUs. The
  handoff tail was disassembled: nothing between `mov rdi,rax` and `jmp rax`
  writes RDI.

## [0.9.0] — 2026-11-01

Pre-EBS hardening: closes audit **F8**, the two remaining M7 hooks, and the `rdrand` fault found
at 0.8.3. Magic `'AGNO'`, struct version `2`, `struct_size 0x80` and `RDI = &boot_info` are
untouched, and every `boot_info` field keeps its offset and type.

### Changed

- **`memmap_phys` now points at its own allocation on every boot.** This is the one behaviour a
  consumer can see. The map was inside gnoboot's image; it is now in a separate `EfiLoaderData`
  region. A consumer that stays within `memmap_count` × `memmap_entsize` is unaffected, and agnos
  1.57.14 boots unchanged, but the spec's § 7 lifetime rule moved with it: the map now describes
  its own pages. **This has not run on iron.**
- **The image dropped 35,328 → 22,016 bytes**, because the 16 KB `mm_buf` is gone.
- **`memmap_entsize` below 40 now fails at `MM`.** It was only checked for zero, and
  `sizeof(EFI_MEMORY_DESCRIPTOR)` is 40.

### Fixed

- **Audit F8: the memory map can grow.** A fixed 16 KB buffer meant a machine past about 340
  descriptors stopped at `MM` and could not boot. gnoboot now asks firmware for the size, allocates
  that plus 8 KB of slack, and captures the map into it. There is one path for every boot rather
  than a fallback only large maps would reach, so every boot and CI run exercises it. Reproduced
  first: 400 fragmented allocations stop 0.8.3 at `fail @ MM`, and reach `Launching kybernet` here.
- **A PIE load on a CPU without `RDRAND` no longer faults.** gnoboot ran `rdrand` without checking
  CPUID, so such a CPU took `#UD` in firmware. It now checks CPUID and takes the existing
  deterministic fallback.

### Added

- **Memory-map sanity check, failure code `RAM`.** Requires one free region and at least 64 MB of
  RAM usable after EBS, checked before the handoff banner prints. It counts usable RAM, so
  firmware's share pushes a 64 MB machine under the line and `-m 64M` is rejected; 72 MB passes.
- **`boot_info` self-consistency check, failure code `BI`.** The last step before EBS, it asserts
  the identity fields, the spec's "never 0" fields, the reserved flag bits, and the field pairs. It
  only reads memory, so the map key stays valid.
- **`tests/pre_ebs.sh`**, run in CI. Forces `RAM` with a 64 MB guest, and builds modified copies of
  the source to force `BI` and an oversized map. Disabling either hook fails exactly its own case.
- **`QEMU_MEM` and `QEMU_CPU` hooks in `tests/ovmf_smoke.sh`**, and a no-`RDRAND` case in
  `tests/kaslr.sh`.

### Verified

Structural PASS. OVMF runtime PASS on real agnos 1.57.14. `malformed_kernel.sh` **18/18**.
`multi_ptload.sh` PASS on ET_EXEC and PIE kernels. `pre_ebs.sh` PASS, and again under Ubuntu noble's
`dash` and OVMF firmware. `kaslr.sh` PASS. `cyrius test`, `bench` and `fuzz` green. `cpu_has_rdrand`,
`rdrand_u64`, the landing and the handoff tail disassembled: nothing between `mov rdi,rax` and
`jmp rax` writes RDI. **`flags` bit 2 observed end to end for the first time:** with RDRAND off the
kernel received `flags=0x6` and `kernel_base=0x2000000`; the RDRAND-on control got `0x2` and a slide.
**Not run on iron.**

## [0.8.3] — 2026-11-01

ET_DYN / KASLR runtime coverage. No code path in the bootloader changed and there is no ABI
change; against the 0.8.2 image the binary differs by **one byte**, the banner's patch digit at
`0x401A`.

No gnoboot gate had ever run the PIE branch, and `state.md` recorded no run of it since the v0.7.0
rewrite. That branch now has real results.

### Added

- **`tests/kaslr.sh`, the KASLR gate.** Boots a real PIE kernel and asserts each boot lands in
  `[32 MB, 254 MB)`, 2 MB-aligned, reaches `Launching kybernet`, and that the base varies between
  boots. Fails on all four mutants tried: stuck slide, no slide, misaligned slide, unslid entry.
  Not run in CI, because the agnos release asset is ET_EXEC; it is on the release checklist.
- **`tests/build_pie_agnos.sh`.** Builds a PIE agnos from copies under `build/` with agnos's pinned
  toolchain, so it cannot overwrite the ET_EXEC `build/agnos` the other gates boot or change the
  default toolchain. Treats an ET_DYN file as success, because agnos's `build.sh` exits 1 after a
  good PIE link: its post-link check expects the ET_EXEC entry point.
- **`SERIAL_LOG` hook in `tests/ovmf_smoke.sh`**, which keeps the whole capture for a caller.

### Verified

- **The image is where gnoboot says.** On 10 of 10 boots the QEMU monitor showed the ELF header at
  the reported base and not at `0x100000`, with RIP inside the slid image on every sample. This is
  independent of the kernel's echo of `kernel_base`. The gate does not repeat it.
- **The re-roll and the fallback both work.** At 128 MB every base landed inside usable RAM, which
  requires re-rolling. A mutant forced to `0x100000` still reached `Launching kybernet`, so the
  source's "still correct — the kernel is RIP-relative" holds.
- **The multi-segment span allocation works.** `multi_ptload.sh` passes on the PIE kernel.
- Structural PASS, OVMF runtime PASS on real agnos 1.57.14, `malformed_kernel.sh` **18/18**,
  `multi_ptload.sh` PASS, `kaslr.sh` PASS, `cyrius test`, `bench` and `fuzz` green. **Not run on
  iron.**

### Known issues

- **gnoboot executes `rdrand` without checking CPUID.** Loading a PIE kernel on a CPU without RDRAND
  faults with `#UD` at gnoboot's own instruction, so the v0.7.0 "KASLR fails loudly" work covers
  RDRAND failing but not RDRAND being absent. ET_EXEC kernels never reach it, and agnos needs RDRAND
  itself, so nothing shipping hits this today. Slotted for 0.9.0.
- **Still unexercised:** RDRAND exhausting its retries, which sets `flags` bit 2. QEMU's RDRAND does
  not fail, so no gate can reach it.

## [0.8.2] — 2026-11-01

Real boot gates in CI. No code path in the bootloader changed and there is no ABI change;
against the 0.8.1 image the binary differs by **one byte**, the banner's patch digit at
`0x401A`.

### Fixed

- **CI ran no boot gate, and all three reported success.** `tests/ovmf_smoke.sh` probed
  `OVMF_CODE.fd`, but Ubuntu noble ships `OVMF_CODE_4M.fd`, so the smoke step exited 0 at its
  SKIP branch in 0 seconds. The script now probes the `_4M` names.
- **A boot gate could report PASS without booting.** `malformed_kernel.sh` and `multi_ptload.sh`
  treated `ovmf_smoke.sh`'s exit status as the result, and its SKIP exited 0. With QEMU absent and
  a kernel present, `malformed_kernel.sh` printed `gate: PASS` and exited 0 with nothing booted.
  Measured with QEMU hidden from `PATH`, old scripts against new.

### Changed

- **A gate that cannot run now exits 77, not 0.** Any non-zero exit fails a CI step, so a gate
  that did not run can no longer look like one that passed. `malformed_kernel.sh` and
  `multi_ptload.sh` pass an inner 77 through. Local runs still print `SKIP`, but anything that
  reads these scripts' exit status will now see 77.
- **CI boots a real kernel.** New `tests/fetch_agnos.sh` downloads the `agnos-x86_64` release
  asset and checks it against that release's `SHA256SUMS`, then CI passes it as `AGNOS_KERNEL`.
  The version is pinned in new `tests/AGNOS_VERSION`, so a kernel release cannot move CI
  unannounced. The two kernel gates are per-push gates now, not local-only.
- **`multi_ptload.sh` gets `QEMU_TIMEOUT=60` in CI.** Its marker takes about 8 s on a fast host
  against a 25 s default, the tightest margin of the three. QEMU always runs to its deadline, so
  this step costs 2 minutes.
- **`tests/verify_pe.sh` asserts the banner matches `VERSION`.** Byte lists have been plain data
  since cyrius 6.6.16, so this needs no QEMU. It fails on a bumped `VERSION` with a stale banner,
  which is the 0.7.2 mistake.

### Verified

Locally: structural PASS, OVMF runtime PASS on real agnos 1.57.14, `malformed_kernel.sh`
**18/18**, `multi_ptload.sh` PASS, `cyrius test`, `bench` and `fuzz` green. The same gates also
pass in a simulation of the runner: Ubuntu noble's `dash` and OVMF firmware, the fetched kernel,
and CI's step order. **Not yet proven in CI itself**, which needs a push, and **not run on iron.**

## [0.8.1] — 2026-11-01

Toolchain pin bump, `6.7.9` → `6.7.18`, the latest release. No ABI change: magic `'AGNO'`,
struct version `2`, `struct_size 0x80` and `RDI = &boot_info` are untouched.

**Measured inert.** The unchanged source under 6.7.18, with `lib/fnptr.cyr` re-vendored, builds
the 0.8.0 image byte for byte (35,328 bytes, `bf2ac65f…`). The version bump then moves exactly
**one byte**: file offset `0x401A`, the banner's patch digit.

### Changed

- **Toolchain `6.7.9` → `6.7.18`.** The UEFI mentions in the cyrius CHANGELOG for this range are
  all its own test infrastructure. Pin, `~/.cyrius/current` and latest-published now agree.
- **`lib/fnptr.cyr` re-vendored from the 6.7.18 snapshot.** Comment-only delta; all nine bodies
  stay unreachable.

### Known issues

- **`stdlib = ["fnptr"]` stays commented out.** The declared form still fails at 6.7.18 with
  `reserved intrinsic name 'fncall0'`.
- **CI's three boot gates still SKIP and report success.** Everything below was run locally.

### Verified

Structural PASS. OVMF runtime PASS booting real agnos 1.57.14. `malformed_kernel.sh` **18/18**.
`multi_ptload.sh` PASS. `cyrius test`, `bench` and `fuzz` green. `ud2 ud2` clean. The disassembly
results from 0.7.3 carry over because the code is byte-identical. **Not run on iron.**

## [0.8.0] — 2026-11-01

Toolchain pin bump, `6.6.20` → `6.7.9`. No ABI change: magic `'AGNO'`, struct version `2`,
`struct_size 0x80` and `RDI = &boot_info` are untouched.

**Measured inert.** The unchanged source under 6.7.9, with `lib/fnptr.cyr` re-vendored, builds
the 0.7.3 image byte for byte (35,328 bytes, `ec7393fc…`). The version bump then moves exactly
**two bytes**: file offsets `0x4016` and `0x401A`, the banner's minor and patch digits.

### Changed

- **Toolchain `6.6.20` → `6.7.9`.** The cyrius CHANGELOG has no UEFI entry in this range.
- **`lib/fnptr.cyr` re-vendored from the 6.7.9 snapshot.** A real code delta this time: `cx` arms
  for every `fncallN`, and `fncall8`'s argument order on Linux, macOS and agnos. None of it
  reaches an EFI image, and all nine bodies stay unreachable.
- **Re-vendoring now uses `cyrius lib sync --no-lock`**, recorded in `cyrius.cyml`.

### Known issues

- **`stdlib = ["fnptr"]` stays commented out.** The declared form still fails at 6.7.9 with
  `reserved intrinsic name 'fncall0'`.
- **CI's three boot gates still SKIP and report success.** Everything below was run locally.

### Verified

Structural PASS. OVMF runtime PASS booting real agnos 1.57.14. `malformed_kernel.sh` **18/18**.
`multi_ptload.sh` PASS. `cyrius test`, `bench` and `fuzz` green. `ud2 ud2` clean. The disassembly
results from 0.7.3 carry over because the code is byte-identical. **Not run on iron.**

## [0.7.3] — 2026-11-01

Toolchain pin-bump patch release, `6.6.2` → `6.6.20`. No ABI change: magic `'AGNO'`,
struct version `2`, `struct_size 0x80` and `RDI = &boot_info` are untouched.

**Measured, not assumed.** Unlike the last two pin bumps this one is **not** inert: the
compiler changes the image, 37,376 → **35,328 bytes**. The version bump on top of that is
exactly **one byte** against a same-compiler build: file offset `0x401A`, the banner's
patch digit.

### Fixed

- **The boot banner has read the wrong version since 0.7.2.** The 0.7.2 cut bumped `VERSION`
  but not `msg_pre`, so the shipped `0.7.2` binary prints `gnoboot v0.7.1: handing off to
  kernel` and fails `tests/ovmf_smoke.sh`, whose expected string derives from `VERSION`. The
  boot itself was unaffected: that binary reaches the AGNOS shell. Fixed at this cut.

### Changed

- **Toolchain `6.6.2` → `6.6.20`.** Three of the intervening changes matter here:
  - **6.6.5 — UEFI entry alignment.** Firmware calls ran with rsp 8 bytes off 16-byte
    alignment. The landing now parks the entry rsp (`lea r13,[rsp]`), seeds `sub rsp,8`,
    opens a `0x20` frame (was `0x28`), and returns through `mov rsp,r13; ret`. This is the
    headline fix for a bootloader, and it changes the code every firmware call runs under.
  - **6.6.5 — bare-statement `fncallN` is lowered inline.** The last three `fncall2` `SetMode`
    calls stopped calling the vendored body, so the build's note moved from 8 to **9
    unreachable fns**. `lib/fnptr.cyr` is no longer live code on the boot path.
  - **6.6.16 — byte lists are baked into the image**, which is the 2 KB. The banner, `msg_fail`
    and `boot_info` are now data in `.rdata` rather than stores run at entry, so the `AGNO`
    magic is no longer an immediate in `.text`. `.rdata` is writable, so `efi_fail`'s in-place
    patch still works; `malformed_kernel.sh` exercises it.
- **`lib/fnptr.cyr` re-vendored from the 6.6.20 snapshot.** Comment-only delta; every
  non-comment line, `fncall2`'s body included, is unchanged.
- **`stdlib = ["fnptr"]` is commented out in `cyrius.cyml`.** This works around a cyrius bug
  present at 6.6.20 and still at 6.7.18. 6.6.20 refuses `fn fncallN` outside an included file
  named `fnptr.cyr`, and the `#@pkgver` declaration has no trailing newline, so the first
  prelude include's `#@file` marker lands mid-line and that file reads as `<source>`. `fnptr`
  is gnoboot's only dep, so it always sits there, and build, test, bench and fuzz all failed
  with `reserved intrinsic name 'fncall0'`. `src/main.cyr`'s own include is sufficient and
  `lib/fnptr.cyr` stays vendored, so the build command is unchanged. **Re-vendoring is now
  manual, and a bare `cyrius lib sync` dumps the full 113-file snapshot**: see `state.md`
  § Toolchain. The roadmap tracks restoring the line.

### Known issues

- **CI's three boot gates SKIP and report success.** `tests/ovmf_smoke.sh` probes
  `OVMF_CODE.fd`, Ubuntu noble ships `OVMF_CODE_4M.fd`, and the two kernel gates have no agnos
  ELF. That is how the stale banner got a green `0.7.2` release. Everything below was run
  locally, not in CI.

### Verified

Structural PASS. OVMF runtime PASS booting real agnos 1.57.14. `malformed_kernel.sh` **18/18**.
`multi_ptload.sh` PASS. `cyrius test`, `bench` and `fuzz` green. `ud2 ud2` clean. Entry
landing, `rdrand_u64` and the handoff tail re-disassembled: nothing between `mov rdi,rax` and
`jmp rax` writes RDI. **Not run on iron**, which matters more than usual here because the entry
sequence changed.

## [0.7.2] - 2026-09-11

### Changed

- **Toolchain `6.5.36` → `6.6.2`.** Migrated to the `Result` value form:
  3 first-party file(s) changed. Every surface re-verified — build, tests, and any
  bench/fuzz/distlib target the repo ships.


> **Next-cycle signpost for the AMD-Zen Quiet-Boot scanout residue** (closed out at 0.4.2): the gnoboot-side GOP `SetMode` lever is exhausted on archaemenid. **Do NOT propose another SetMode variant** — both same-mode (0.4.1, Attempt 74) and different-mode bounce (0.4.2, Attempt 78) are firmware-elided on AMD Zen UEFI. Next channel for the bug is **kernel-side**, not gnoboot-side: either a minimal-redesign port of Linux's HUBP `clear_tiling` sequence (per amd-gfx ML; 3-6 MMIO writes per HUBP; DCN1→DCN3 register offsets inherited; Cezanne PCI BAR0 of `1002:1638`), OR an architectural decision about adopting shadow-buffer semantics for the AGNOS FB-console layer (simpledrm-style, per `archintel` Attempt 79 cross-check finding). Intel cross-check on archintel was structurally inconclusive (no BGRT table, hybrid Intel+NVIDIA GPU, Linux uses simpledrm). Older single-iGPU Intel box with BGRT-publishing firmware is the parked future discriminator. Full closeout record in `agnosticos/docs/development/iron-nuc-zen-log.md` § Attempt 79; memory pin: `project_amd_zen_scanout_residue`.

> ⚠⚠ **THE SIGNPOST ABOVE IS A DIRECT RISK TO THE MODE SELECTION BELOW — and a QEMU pass does not
> refute it.** It records that on AMD Zen UEFI `SetMode` is **firmware-elided**: both same-mode and
> different-mode bounce forms were measured as no-ops on archaemenid across Attempts 74 and 78.
> Native-resolution selection is a *different use* of that lever (choose a larger mode, rather than
> bounce to force a scanout reset), so the 0.4.2 closeout does not cover it — but it rides the identical
> firmware call that was measured inert **on this exact box**. QEMU/OVMF honoured it (800x600 →
> 2048x2048); **archaemenid may ignore it and boot 800x600 exactly as before.**
> That is what `fb_mode_chosen` (0x6C) is for: if a burn reports `fb_mode_chosen != fb_mode_current`,
> gnoboot picked a better mode and the firmware refused it — the elision again — and the answer moves
> **kernel-side to a real DCN modeset**. ⛔ On that outcome, do NOT propose another SetMode variant.

## [0.7.1] — 2026-08-29

Toolchain pin-bump patch release that grew a spec and a struct on the way. Three things
landed: the `cyrius.cyml` pin `6.5.35` → `6.5.36`, roadmap **M4** —
[`docs/standards/handoff-protocol.md`](docs/standards/handoff-protocol.md), the
authoritative handoff contract — and the **one live bug that writing the spec exposed**.

**Measured, not assumed** (the v0.6.2 discipline). Building the pre-bump and post-bump
trees under the same compiler produces binaries differing in **zero bytes**: `lib/fnptr.cyr`
is byte-identical between the 6.5.35 and 6.5.36 stdlib snapshots — including the live
`fncall2` body that three statement-position `SetMode` calls still reach — so the
re-vendor is provably inert, and nothing in 6.5.36 changes gnoboot's emit. The version
bump then contributes **exactly one byte**: file offset `0x3CE2`, the banner's patch digit
`'0'` → `'1'`. The pin-drift warning that rode every build since the v0.7.0 cut is gone.

### Fixed

- **`fb_mode_chosen` had never once reached the kernel** — handoff-protocol erratum **E1**.
  It was declared as a `u32` at `0x6C`; `fb_size` is a `u64` at `0x68` occupying
  `0x68`–`0x6F`. **They overlapped**, and `src/main.cyr` wrote `0x6C` first (the
  mode-selection block) and `0x68` second (the post-`SetMode` geometry re-read) — so the
  `u64` store landed last and destroyed the mode on every boot since v0.6.1. A consumer
  reading `0x6C` got the **high 32 bits of `FrameBufferSize`**, which is `0` for any
  framebuffer under 4 GB. Always `0`. Every release since v0.6.1.

  **This is the field the AMD-Zen scanout question depends on.** Its only purpose is
  letting an iron burn distinguish *"no larger mode was offered"* from *"gnoboot selected
  a larger mode and the firmware refused it"*. Because it always read `0`, on any machine
  whose `fb_mode_current` is non-zero the diagnostic reported a **false positive** pointing
  at the wrong conclusion — and it would have done so on the next archaemenid burn.

  **Reordering the two stores was not an available fix.** Writing `0x6C` last puts
  `best_mode` into the upper half of `fb_size`, and agnos reads that field with a full
  `load64(bi + 0x68)` — it would have seen a multi-gigabyte framebuffer and handed that
  extent to its write-combining remap. The fields had to be **separated**.

  Fixed by relocating `fb_mode_chosen` to **`0x78`** and growing the struct **120 → 128
  bytes** (`struct_size` `0x78` → `0x80`). `0x6C` is no longer a field and must not be
  read; `0x7C`–`0x7F` is reserved padding and the next append site.

### Changed

- **`cyrius.cyml` toolchain pin `6.5.35` → `6.5.36`**, with `lib/fnptr.cyr` re-vendored
  from the matching snapshot (`cyrius lib sync` after the pin bump, never before, and
  never `--full`). Verified byte-identical against both the 6.5.35 and 6.5.36 snapshots.
- **`boot_info` is 128 bytes**, `struct_size` = `0x80`. **`version` stays `2`, and this is
  not an ABI break**: the growth is append-only under the new spec's § 6 — every
  pre-existing field keeps its offset and type, so a v2 fixed-offset reader is unaffected.
  It also lands inside agnos's existing 128-byte `boot_info_copy`, which takes
  `min(struct_size, 128)` — so the shipped kernel accommodates it exactly, and as a side
  effect the 8-byte over-read that copy has always performed against a 120-byte struct
  goes away.

### Added

- **[`docs/standards/handoff-protocol.md`](docs/standards/handoff-protocol.md) — roadmap
  M4, the authoritative handoff contract.** Register convention and machine state at
  entry; every field with its type, offset, absent-value and introducing version; what
  gnoboot guarantees about the loaded kernel image; the compatibility rules; the
  validation a consumer *must* perform; memory-lifetime ownership after
  `ExitBootServices`; per-field consumer status against agnos 1.56.52; and an errata
  section.

  **Audit finding F5 is settled: `boot_info` is a flat, fixed-offset struct. There is no
  tag stream and there will not be one.** Not a ratification of the accident that
  destroyed the old END terminator — a decision: the inlined-field layout exists precisely
  because the kernel's boot canary reads `fb_phys` from raw assembly at entry instruction
  one, a tag walker over firmware-influenced data is an unbounded loop of exactly the
  class the 2026-08-29 audit was written to remove, and fixed offsets are checkable by
  inspection where a tag stream is not. Evolution is **append-only**, with `struct_size`
  as the sole authority and `0` always meaning absent.

  Documenting the layout field-by-field is what surfaced E1 — the overlap is invisible in
  a comment block listing offsets in the order they were added, and obvious in a table
  sorted by address.

### Cross-repo — filed, not changed

- **agnos reads `struct_size` as a `u64`** — erratum **E2**. `kernel/arch/x86_64/mbi.cyr`
  does `load64(src + 8)`, which captures `flags` in the upper half, so `ssz` is always
  ≳2³² whenever any flag bit is set. Its `min(struct_size, 128)` clamp is therefore
  **always 128** — the clamp was added specifically to stop a fixed 128-byte copy from
  over-reading gnoboot's 120-byte struct, and reading the field as a `u64` makes that fix
  inert. Benign today (the over-read stays inside gnoboot's `.data`), but it means agnos
  has no working bound from `struct_size`, which is the one mechanism the spec's
  forward-compatibility rules rely on. Fix is `load32(src + 8)`. gnoboot does not modify
  agnos.
- **`flags` bit 2 (`kaslr_no_entropy`) has no kernel-side reader yet.** Until it does, a
  KASLR report cannot distinguish a real slide from the deterministic fallback.
- **`fb_mode_chosen` needs a kernel-side reader at `0x78`** for the scanout question to be
  answerable from a burn. It carried no valid value before this release, so there is
  nothing to migrate — only something to add.

### Verified

- Build clean under cyrius 6.5.36 with the pin matching; no drift warning. Structural gate
  **PASS**. OVMF runtime gate **PASS** — `gnoboot v0.7.1: handing off to kernel`, booting
  the real agnos ELF64. `tests/malformed_kernel.sh` **18/18**. `tests/multi_ptload.sh`
  **PASS**. `ud2 ud2` scan clean.
- **The struct growth is consumer-compatible, demonstrated rather than argued**: agnos
  1.56.52 validates `magic`, requires `struct_size >= 0x78`, and copies
  `min(struct_size, 128)` — the OVMF boot reaching the kernel proves the 128-byte struct
  passes that validator unchanged.
- Field disjointness re-checked arithmetically after the move: `fb_size` `0x68`–`0x6F`,
  `kernel_base` `0x70`–`0x77`, `fb_mode_chosen` `0x78`–`0x7B`, all within `struct_size`
  `0x80`. No pair overlaps.
- **Still not covered**: the ET_DYN / KASLR path (agnos links ET_EXEC), unchanged from
  v0.7.0.

## [0.7.0] — 2026-08-29

**ELF-load hardening.** The kernel-load path is now bounds-checked against the file it
is reading, every firmware `Read` is checked for a short transfer, and **all**
`PT_LOAD` segments are loaded instead of only the first. Scoped by
[`docs/audit/2026-08-29-audit.md`](docs/audit/2026-08-29-audit.md) (findings F1–F4, F6,
F7, F9); merges roadmap **M5** (multi-`PT_LOAD`) and **M7** (validation hooks), which
the audit found to be the same twenty lines of code.

**Not an ABI change.** Magic `'AGNO'`, struct version `2`, `struct_size 0x78`, and
`RDI = &boot_info` are untouched. The only handoff-visible addition is `flags` **bit 2**
(`kaslr_no_entropy`), which is additive — a v2 reader that ignores it behaves exactly as
before.

**The realistic trigger was never an attacker.** Anyone who can write `\boot\agnos` can
simply supply a valid kernel, which `SECURITY.md` explicitly accepts. It was a
**truncated** kernel — an interrupted `dd`, a bad USB write, a failed ISO build. Before
this release that loaded "successfully" and jumped into whatever `AllocatePages` returned
(UEFI 2.x §7.2: *"undefined"*), triple-faulting with no console. It now prints a 4-char
code before EBS, which is the entire reason the failure-code mechanism exists.

The model for all of it was already in the tree: `load_esp_blob()`, the *optional*
initramfs/cmdline loader added at v0.5.0, has done `GetInfo`-sizing and short-read
checking from the day it landed. **The optional path was strictly safer than the
mandatory one for two releases.**

### Security

- **Kernel ELF validation is now a gate, not a sanity check** (audit **F1**). The
  pre-load check was a single byte (`0x7F`). Any file starting with `0x7F` then had its
  `e_phoff` — an arbitrary u64 — drive `SetPosition`, and its program header drive
  `AllocatePages` and `Read`, before the downstream 4-byte magic re-check could object.
  That re-check is a backstop that fires *after* the allocation and the copy. Now
  validated up front: all four magic bytes, `EI_CLASS` = ELFCLASS64, `EI_DATA` =
  ELFDATA2LSB, `e_type` ∈ {ET_EXEC, ET_DYN}, `e_machine` = EM_X86_64, `e_phentsize` = 56.
  `e_type` is also read as a full `load16` — the old `load8` would have accepted `0x0102`
  as ET_EXEC.
- **Short reads are detected** (audit **F3**). UEFI 2.10 §13.5.1 lets `Read` transfer
  fewer bytes than asked and still return `EFI_SUCCESS`, rewriting `BufferSize` to what
  actually arrived. The kernel segment read and both header reads never compared it back,
  so a truncated kernel loaded short, succeeded, and left the unread tail as undefined
  memory — the BSS zero-fill covers only `[p_filesz, p_memsz)`, not `[actual, p_filesz)`.
- **Every segment field is bounded** (audit **F4**). `\boot\agnos` is sized via `GetInfo`
  first, and `p_offset` / `p_filesz` / `p_memsz` / `p_paddr` are each checked against it.
  Two distinct hazards closed: `p_filesz > p_memsz` was never rejected, so the `Read`
  overran an allocation sized from `p_memsz`; and `p_memsz` in
  `[0xFFFFFFFFFFFFF001, u64::MAX]` wrapped `(p_memsz + 0xFFF) / 0x1000` to **zero pages**.
  The 256 MB cap is the kernel's own per-proc-CR3 identity ceiling, which makes the page
  arithmetic provably wrap-free rather than merely defended.
- **KASLR fails loudly instead of open** (audit **F6**). `rdrand_u64` never checked CF. On
  failure `rcx` is architecturally 0, and because the 16× re-roll loop called the same
  failing instruction every time, all 16 rolls returned the same value — the kernel loaded
  at a fixed 32 MB and reported a `kernel_base` that is a perfectly legal slide value.
  **The security property failed silently and indistinguishably.** Now: 10 retries per
  Intel's DRNG guidance, and on exhaustion `boot_info` **flags bit 2 (`kaslr_no_entropy`)**
  is set so the kernel can report *"KASLR: entropy unavailable"* rather than a base that
  merely looks random.
- **The KASLR slide can no longer escape its window** (audit **F7**). The normalizer was
  `if (r < 0) { r = 0 - r; }`; negating `i64::MIN` is the identity, and cyrius `%` is
  C-truncated, so the slide would have landed below the 32 MB floor. Both semantics were
  **measured against the pinned toolchain**, not assumed. Now masks the sign bit.
- **Firmware-supplied counts are bounded consistently** (audit **F9**). The ACPI
  configuration-table walk has capped its count at 256 since v0.5.0; the GOP `QueryMode`
  loop did not, and `load32` zero-extends (verified empirically), so a firmware reporting
  `MaxMode = 0xFFFFFFFF` would have spun ~4×10⁹ `QueryMode` calls pre-EBS. Also now
  guarded: a null `ConfigurationTable` with a non-zero count, and a zero `DescriptorSize`
  dividing the memory-map size.
- **`boot_info` flags are set with read-modify-write OR**, never a bare store. The
  `fb_present` store would have silently cleared `kaslr_no_entropy`.

### Added

- **Multi-`PT_LOAD` kernel loading** (roadmap **M5**, audit **F2**). gnoboot walked
  exactly one program header and hard-failed if it was not `PT_LOAD`. Two consequences,
  both silent: a kernel whose first header is `PT_PHDR` or `PT_INTERP` — ordinary linker
  output — failed at `PT` despite being valid; and a kernel with 2+ `PT_LOAD` segments
  (any hardened RX-text / RW-data split) was **loaded partially and jumped into**. It now
  reads the whole program-header table in one bounded pass, validates every segment before
  allocating anything, takes one contiguous allocation spanning the image so relative
  offsets survive a KASLR slide, then copies each segment and zeroes each BSS gap.
  Reclassified from forward-compat feature to correctness fix.
- **`tests/malformed_kernel.sh`** — the hardening regression gate. Mutates a real agnos
  ELF64 one field at a time and boots **18** corrupted kernels under QEMU+OVMF, asserting
  the specific 4-char failure code for each: 6 identity rejects (`ELF`), 5
  program-header-table rejects (`PHN`), the no-`PT_LOAD` case (`PT`), and 6 segment-bounds
  rejects (`SZ`) including the truncated-kernel case. Reuses `ovmf_smoke.sh` through its
  `AGNOS_KERNEL` + `EXPECT` hooks, so no disk or QEMU logic is duplicated. **All 18 pass.**
  Without this the new checks were unexercised code, and `verify_pe.sh` + `ovmf_smoke.sh`
  would both stay green through a regression that deleted any of them.
- **`tests/multi_ptload.sh`** — the M5 positive gate. Splits the real kernel's single
  `PT_LOAD` into two contiguous ones describing an identical memory layout (fresh
  program-header table appended, `e_phoff` re-pointed; not one byte of kernel code
  changes), then asserts both the original and the split boot through to
  `Launching kybernet`. Booting the baseline too means an environmental failure reports as
  such instead of being misattributed to the split. **Both PASS.**
- **Four new failure codes** — `GI` (GetInfo), `PHN` (program-header table), `SZ` (segment
  bounds), `SHR` (short read). Distinct codes matter disproportionately here: iron has no
  serial cable, so this 4-char string is the entire diagnostic channel for a kernel that
  will not load.
- Both new gates wired into `.github/workflows/ci.yml`. They SKIP without a real agnos
  ELF64 to mutate, so they are local + release gates rather than per-push blockers.

### Fixed

- **The `boot_info` layout comment documented an END terminator that had not existed since
  v0.6.0** (audit **F5**). The v0.6.0 `kernel_base` store at `0x70` overwrote it, so a
  consumer walking tags would read `type = low32(kernel_base)` with `size = 0` and spin or
  run off the end. Nothing shipped walks tags — agnos reads fixed offsets — so nothing was
  broken, but the comment was wrong for two releases. The struct is now documented as what
  it is: **flat, 120 bytes, fixed offsets, no tag stream**. Whether it ever grows a real
  tag stream is M4's call, and M4 was blocked on exactly this.
- **`SECURITY.md` § Threat model claimed defenses that were not implemented.** Its
  *"malformed kernel files … bounds-checked at parse time"* clause was published from
  v0.1.0 and became true only with this release. Reconciled, with the gap recorded rather
  than quietly corrected — a threat model that overstates coverage is worse than one that
  admits the gap, because it stops the next reader from looking. The section's other two
  claims were audit-verified sound and are now annotated as such.

### Verified

- Build clean under cyrius 6.5.36 (pin `6.5.35`; benign drift). Structural gate **PASS**.
  OVMF runtime gate **PASS** — `gnoboot v0.7.0: handing off to kernel`, booting the real
  ~1.9 MB agnos ELF64 through to the AGNOS shell. `ud2 ud2` scan clean (0 occurrences).
- `tests/malformed_kernel.sh` **18/18**; `tests/multi_ptload.sh` **PASS** (baseline +
  split).
- **Both hand-verified codegen idioms re-disassembled** after the `rdrand_u64` rewrite and
  the load-path restructure. `rdrand_u64`: `lea rax,[rbp-0x8]` still precedes the asm
  block, so the lea-into-rax idiom holds across the new retry loop, which emits exactly as
  written (`mov r8,0xa` / `rdrand rcx` / `jb` / `dec r8` / `jne` / `xor rcx,rcx` /
  `mov [rax],rcx`). Handoff tail: `mov rdi,rax` → `mov rax,[rbp-0x198]` →
  `mov [rbp-0x388],rax` → `jmp rax` — **nothing between the two touches RDI.**
- Binary 32,768 → **37,376 bytes** (+4,608). Build still reports `8 unreachable fns`, the
  marker that `fncall2` remains live for the three statement-position `SetMode` calls.
- **Not covered**: the ET_DYN / KASLR path. agnos currently links ET_EXEC, so gnoboot's
  PIE branch — including the new multi-segment span allocation and the F6/F7 fixes — is
  reasoned and disassembled but **not runtime-exercised**. It needs a real PIE kernel.

### Audit — the scoping pass that produced this release

- **`docs/audit/2026-08-29-audit.md` — gnoboot's first security / hardening audit**,
  re-derived from `src/main.cyr` at tag `0.6.2`. Satisfies the v1.0 *"security audit
  pass"* criterion in [`roadmap.md`](docs/development/roadmap.md). **10 findings**
  (F1–F10) and **9 verified-sound** paths (S1–S9). No code changed in this pass — the
  audit is the scoping document for the next cut.

  **Headline finding: `SECURITY.md` documents defenses that are not implemented.**
  Its threat model claims gnoboot defends against *"malformed kernel files … oversized
  program-header counts, malformed PT_LOAD entries. Bounds-checked at parse time; fail
  to a status print before EBS."* None of those three clauses holds — `e_phnum` is
  never read, no `PT_LOAD` field is bounds-checked, and the pre-load ELF check is a
  single byte (`0x7F` only). The section's other two claims — fail-closed
  `GetMemoryMap` and the straight-line `GetMemoryMap`→`ExitBootServices` path — were
  verified **sound**. `SECURITY.md` is reconciled in the same cut that lands the fixes.

  The two HIGH-severity pairs are reachable **non-adversarially** — a truncated
  `\boot\agnos` from an interrupted `dd` / bad USB write / failed ISO build is the
  realistic trigger, not an attacker (who, per the accepted threat model, could simply
  substitute a valid kernel):
    - **No short-read check on the kernel segment `Read`** (`main.cyr:475-477`). UEFI
      2.10 §13.5.1 lets `Read` transfer fewer bytes and still return `EFI_SUCCESS`; the
      BSS zero-fill then covers only `[p_filesz, p_memsz)`, leaving the un-read tail as
      whatever `AllocatePages` returned — **undefined** per UEFI 2.x §7.2 — and gnoboot
      jumps into it.
    - **`p_filesz` / `p_memsz` unbounded** (`main.cyr:440`, `:476`). `p_filesz > p_memsz`
      is never rejected, so the `Read` overruns an allocation sized from `p_memsz`; and
      `p_memsz` in `[0xFFFFFFFFFFFFF001, u64::MAX]` wraps `(p_memsz + 0xFFF) / 0x1000`
      to **`pages = 0`**.

  In both cases `load_esp_blob` — the *optional* initramfs/cmdline path added at
  v0.5.0 — **already guards exactly these**, with a 1 GiB cap whose comment names the
  identical overflow. The mandatory kernel path is the less-safe one.

  Also found: the `0x70` `kernel_base` store added at v0.6.0 **destroyed the boot_info
  tag-stream END terminator** while the in-file layout comment still documents one
  there (F5 — blocks the M4 spec doc); RDRAND CF=0 failure **silently voids KASLR**
  rather than degrading loudly (F6); `0 - i64::MIN` escapes the KASLR window (F7); and
  firmware-supplied counts are bounded inconsistently — the ACPI walk caps at 256, the
  GOP `QueryMode` loop does not (F9).

  Verified sound and unchanged: the no-boot-services-between-`GetMemoryMap`-and-EBS
  rule, the honest 16 KB memmap buffer, path-traversal immunity by construction (all
  three ESP paths are compile-time constants), exact header-read buffer sizing, the BSS
  zero-fill, and the `mov rdi, rax` / `jmp rax` handoff sequence.

  Two cyrius integer semantics the findings depend on were **measured against the
  pinned toolchain**, not assumed: `%` is C-truncated (negative dividend → negative
  remainder), `0 - i64::MIN` stays negative, and `load32` zero-extends.

### Fixed — documentation (landed with the audit pass)

- **`docs/development/state.md`** — corrected two stale claims: v0.6.2 was recorded as
  *"awaiting user tag"* when it is tagged (`0.6.2` → `741e935`), and the Toolchain
  section claimed the pin-drift warning was *"gone"* when drift has reappeared (local
  `cycc` `6.5.36` vs pin `6.5.35`; harmless — nothing in 6.5.36 is a gnoboot
  dependency). Added an **Audit** section.
- **`docs/development/roadmap.md`** — M5's scope text lists *"zero-fills BSS"* as future
  work. The code has done it since Step 7 (`main.cyr:503-511`); the audit records it as
  verified-sound S6. Text corrected.

## [0.6.2] — 2026-08-26

Toolchain pin-bump patch release. Advances the `cyrius.cyml` pin `6.2.44` → `6.5.35`, re-vendors
`lib/fnptr.cyr` from the matching stdlib snapshot, and bumps the banner version string. **No gnoboot
source behavior change** beyond the banner — the boot path, handoff contract (magic `'AGNO'`, struct
version `2`, `struct_size 0x78`), and ABI are identical to v0.6.1. Structural + OVMF gates green
(banner reads `gnoboot v0.6.2`).

**Measured, not assumed:** building the pre-bump and post-bump trees under the same compiler produces
binaries differing in **exactly one byte** — file offset `0x2CE9`, the `imm8` of
`mov byte [rcx+0x1a], 0x32`, which is the banner's patch digit `'1'` → `'2'`. The `lib/fnptr.cyr`
refresh contributes zero emitted bytes.

### Changed

- **`cyrius.cyml` toolchain pin `6.2.44` → `6.5.35`** — `6.5.35` is the latest *released* cyrius
  (published 2026-08-22; the `install.sh` release asset resolves, so CI can install it) and is also
  the local wrapper version, so the pin-drift warning that rode every build since v0.5.1 clears.
  Two in-range changes actually reach gnoboot:
    - **6.5.17** — `fncall0..fncall8` are now lowered by the compiler as inline indirect calls
      instead of calling into `lib/fnptr.cyr`. Under `CYRIUS_TARGET_EFI=1` that takes the MS-x64
      `ECALLPTR_PE` path (shadow space, 16-byte stack alignment, and the 6.4.43 fix that leaves
      `r12`/`r14`/`r15` untouched).

      **The lowering fires in expression position only — it reaches 25 of gnoboot's 28
      `fncallN` sites, not all 28.** The three exceptions are the statement-position,
      result-discarded calls `fncall2(fn_setmode, …)` at `src/main.cyr:547`, `:549` and `:596`
      — the GOP `SetMode` bounce and its two restores. A bare statement of the form
      `IDENT(...)` never enters the expression parser, so those three still `call` the vendored
      `fncall2` trampoline (confirmed by disassembly: three `call 0x1400010c2` sites in the
      emitted image). They run pre-EBS on every boot where `LocateProtocol(GOP)` succeeds, so
      `lib/fnptr.cyr` remains **live code on the boot path**, not documentation.

      This is why the build reports `8 unreachable fns (1241 bytes)` while nine `fncallN`
      bodies are vendored: `CYRIUS_DCE_VERBOSE=1` lists `fncall0, fncall1, fncall3..fncall8`
      as dead — `fncall2` is absent. Note the two call forms differ in how they get their
      stack alignment: the inlined form force-aligns (`and rsp,-16` before `sub rsp,0x20`),
      while the `fncall2` trampoline relies on prologue-derived alignment.
    - **6.5.35** — a register-allocator release (loop-aware live intervals). gnoboot's two
      hand-verified codegen idioms are unaffected: cyrius skips register allocation for any fn whose
      body contains inline asm, and both `efi_main` and `rdrand_u64` do. Re-verified by disassembly
      rather than assumed — see **Verified** below.
- **`lib/fnptr.cyr` re-vendored to the 6.5.35 snapshot** via `cyrius lib sync` — **comment-only**:
  a single +17/−0 hunk adding an "Extern-C prerequisite — a glibc-compatible `%fs`" note. Zero code
  lines; all nine `fncall0..8` bodies byte-identical. Note that `cyrius lib sync` vendors from the
  **manifest pin**, not the installed wrapper — so the pin bump has to land first, or the sync
  silently re-vendors the old snapshot and reports success.
- **Banner version string `v0.6.1` → `v0.6.2`** (`msg_pre` in `src/main.cyr`). `tests/ovmf_smoke.sh`
  derives `EXPECT` from `VERSION` as of 0.6.1, so no test edit was needed.

### Fixed

- **`src/main.cyr` mislabelled the 0.6.1 native-resolution work as `0.7.0` in two comments** —
  the `boot_info` field map entry for `fb_mode_chosen` (0x6C) at line 181, and the
  `NATIVE-RESOLUTION MODE SELECTION` section banner at line 551. Both shipped in **0.6.1**.
  Comment-only; offsets, widths, and semantics were all correct.
- **`docs/guides/getting-started.md` still described the OVMF smoke's default `EXPECT` as
  `gnoboot v0.1.0`, read "from `src/main.cyr`'s banner constant"** — stale since 0.2.0, and wrong
  about the mechanism since 0.6.1 made `EXPECT` derive from `VERSION`. Reworded version-free so it
  cannot rot again.

### Verified

- Structural gate (`tests/verify_pe.sh`) PASS — subsystem `0x000A`, `NX_COMPAT` set, no
  `RELOCS_STRIPPED`.
- OVMF runtime gate (`tests/ovmf_smoke.sh`) PASS — `gnoboot v0.6.2: handing off to kernel` observed
  on ConOut, booting the real 1.9 MB `agnos` ELF64 payload.
- `ud2 ud2` scan clean (0 occurrences) — the signature of the v6.0.0
  `CYRIUS_TARGET_EFI ⇒ CYRIUS_TARGET_WIN` regression gnoboot filed at v0.4.x.
- **Handoff sequence re-disassembled** — checked rather than assumed, because 6.5.35 is a regalloc
  release:

  ```
  mov  rax, 0x1400061b0      ; &boot_info
  mov  [rbp-0x2b0], rax
  mov  rdi, rax              ; RDI = &boot_info
  mov  rax, [rbp-0x108]      ; kernel_jump_target — touches rax only
  mov  [rbp-0x2b8], rax
  jmp  rax
  ```

  Nothing between `mov rdi, rax` and `jmp rax` writes `RDI`. The `rdrand_u64` idiom
  (`lea rax,[rbp-8]` → `rdrand rcx` → `mov [rax], rcx`) holds too.

## [0.6.1] — 2026-08-03

### Fixed — the OVMF smoke's banner gate was pinned to a stale version

`tests/ovmf_smoke.sh:25` hardcoded `EXPECT="gnoboot v0.5.1: …"` while `VERSION` read `0.6.0`, so the
banner check had been failing for an entire release — and a stale literal in the *test* is
indistinguishable from a broken build. `EXPECT` now derives from `VERSION`, so a bump cannot leave it
behind again. (Found by bumping to 0.6.1 and watching the gate fail for the wrong reason.)

### Added — native-resolution GOP mode selection

gnoboot previously **inherited** whatever GOP mode the firmware left and restored it verbatim. On
archaemenid that is 800x600 while the panel link trains at 2560x1440, so the AGNOS desktop rendered
into the upper-left eighth of the screen — not an upscale, just a small surface on a large panel.

`efi_main` now enumerates every mode via `QueryMode` (protocol vtable offset 0x00) and `SetMode`s the
largest `width * height` whose `PixelFormat` is **0 (RGB)** or **1 (BGR)**. Formats 2 (BitMask) and
3 (BltOnly) are refused: the kernel writes the framebuffer directly and BltOnly has no linear
framebuffer at all, so inheriting one would hand AGNOS a surface it cannot draw into.

This matches the convergent loader shape — Limine, systemd-boot, GRUB `gfxmode` and Linux efifb all
select a mode rather than inheriting one.

⚠ **Fail-safe by construction.** `best_mode` is seeded with `cur_mode`, so firmware offering nothing
usable leaves the boot byte-identical to before this change. A `SetMode` that returns non-zero is
followed by a restore to `cur_mode`. The existing post-`SetMode` geometry re-read is unchanged and
remains the ground truth — `boot_info` always reports what is actually live, never what was intended.

**boot_info 0x6C (u32) `fb_mode_chosen`** — new, in previously-reserved space. Records the mode gnoboot
selected. Equal to `fb_mode_current` when nothing better was offered, different when selection fired,
which lets a burn distinguish *"no larger mode existed"* from *"SetMode refused the one we picked"*.
Wire version stays 2; no consumer walks the tag stream.

**Measured (QEMU/OVMF, 30 modes offered):** 800x600 → **2048x2048**
(`fb: mode=0/30 phys=0x80000000 pf=1 w=2048 h=2048 pitch=8192 size=0x1000000`). The AGNOS desktop
still reaches `connected 2, presented 2, exit 95` at the new geometry, and `tests/ovmf_smoke.sh` boots
clean. Archaemenid is expected to select 2560x1440 — **unverified until a burn**.


## [0.6.0] — 2026-06-27

### Added
- **Full-binary KASLR — relocatable PIE-kernel load (pairs with agnos 1.47.4).** gnoboot now loads an
  **ET_DYN (PIE)** AGNOS kernel at a per-boot-randomized physical base:
  - **Slide (`rdrand_u64` + AllocatePages):** for an ET_DYN kernel (program-header `p_paddr=0`), pick an
    RDRAND-chosen, 2 MB-aligned base in **[32 MB, 254 MB)** — above the kernel's fixed 0–18 MB scratch +
    16 MB PMM ceiling, below the 256 MB per-proc-CR3 identity window — and `AllocatePages(AllocateAddress)`
    there. If firmware reserves the slot, re-roll up to 16×, then fall back to the fixed `0x100000` (still
    correct — the kernel is RIP-relative). 111 slots ≈ 6.8 bits of slide.
  - **Computed entry jump:** the handoff jump is derived from the ELF header instead of the hardcoded
    `0x1000A8` — `load_base + e_entry` for ET_DYN (the base-relative `0xA8` entry slides with the base), or
    the absolute `e_entry` for a legacy ET_EXEC kernel.
  - **Base hand-off:** the chosen load base is written to `boot_info+0x70` (the unused END-tag slot, no
    tag-walker consumer) so the kernel reports it as `KASLR: kernel_base=<hex>` for the slide probe.
  - A non-PIE **ET_EXEC** kernel loads at its program-header `p_paddr` and jumps to its absolute entry
    exactly as before — zero behavior change for the fixed-base kernel.
  - Validated by `agnos/scripts/kaslr-smoke.sh` (two boots → two distinct in-window 2 MB-aligned bases) +
    `exec-smoke` 15/15 on a slid kernel (per-proc CR3 maps the slid base).

### Changed
- **Cyrius toolchain pin → 6.2.44** (from 6.2.24): picks up the PIE / `EMITELF64_KERNEL` ET_DYN codegen
  path the KASLR load relies on.

## [0.5.1] — 2026-06-19

Toolchain pin-bump patch release. Advances the `cyrius.cyml` pin
`6.0.47` → `6.2.24` and bumps the banner version string. **No source
behavior change** beyond the banner — the boot path, handoff contract
(magic `'AGNO'`, struct version `2`, `struct_size 0x78`), and ABI are
byte-for-byte identical to v0.5.0. Builds clean on the 6.2.x toolchain;
structural + OVMF gates green (banner now reads `gnoboot v0.5.1`).

### Changed

- **`cyrius.cyml` toolchain pin `6.0.47` → `6.2.24`** — the gnoboot
  banner/source builds clean under the 6.2.x series. `6.2.24` is the
  latest *released* cyrius; the build host's wrapper has drifted to a
  `6.2.25` snapshot that is **not yet fully released**, so the pin is held
  at `6.2.24` (the toolchain CI and consumers can actually install). The
  build emits a benign pin-drift warning against the local `6.2.25`
  wrapper — expected, and the pin is the source of truth.
- **Banner version string `v0.5.0` → `v0.5.1`** (`msg_pre` in
  `src/main.cyr`) and the `ovmf_smoke.sh` default `EXPECT` synced to match.

## [0.5.0] — 2026-06-03

The **boot_info feature-fill** release. Three reserved `boot_info` fields
that have passed `0` since v0.1.0 are now populated from the ESP / firmware
tables, pre-ExitBootServices. All three are **OPTIONAL + benign-on-failure**
(GOP-style): a missing file or absent table leaves the field `0` and the
boot proceeds unchanged — a normal AGNOS boot (writable `.img`, no extra ESP
files) is byte-for-byte unaffected. No struct/ABI change.

Advances the `cyrius.cyml` toolchain pin `6.0.14` → `6.0.47` (the first pin
that both fixes *and* guards the `CYRIUS_TARGET_EFI` `ud2`-at-`fncallN` emit
regression — cyrius v6.0.46). Builds clean; the EFI `ud2 ud2` byte-scan is
clean; structural + OVMF gates green.

### Added

- **`initramfs_phys` (0x10) / `initramfs_size` (0x18)** — loads
  `\boot\initramfs` from the ESP into a fresh `EfiLoaderData` region
  (`GetInfo` → `AllocatePages(AllocateAnyPages, EfiLoaderData)` → `Read`)
  and fills the pair. The upstream dependency for the agnosticos read-only
  live-`.iso` path (RAM root). **Path is format-NEUTRAL by design**:
  gnoboot loads raw bytes and reports phys+size; the kernel owns the
  initramfs format (sovereign INDR today — *not* a Linux `cpio.gz`). The
  earlier `\boot\initramfs.cpio.gz` plan was a Linux-ism that doesn't fit
  AGNOS's kernel-grows-per-native-workload posture; the format is
  deliberately kept out of the gnoboot-visible name so it can evolve
  without re-cutting the loader.
- **`cmdline_phys` (0x20)** — loads `\boot\cmdline` (NUL-terminated UTF-8)
  into an `EfiLoaderData` page and fills the field. Forward-compat: no
  kernel consumer yet.
- **`acpi_rsdp_phys` (0x38)** — walks `SystemTable->ConfigurationTable`
  (`st+0x68` count, `st+0x70` table, 24-byte entries), prefers the ACPI
  2.0 GUID and falls back to 1.0, and stores the matching `VendorTable`
  (the RSDP physical pointer). Unblocks ACPI under UEFI, where the kernel's
  legacy EBDA / `0xE0000` ROM scan finds nothing.
- Shared `load_esp_blob` (2-param, reads stashed root/Open/AllocatePages
  globals) + `guid_eq` helpers. Hardening from the v0.5.0 adversarial
  review: a 1 GiB `fsize` sanity cap (firmware `FileSize` is unchecked),
  a short-read guard (UEFI `Read` may transfer fewer bytes on success),
  and a 256-entry cap on the config-table walk.

### Changed

- **`cyrius.cyml` toolchain pin**: `6.0.14` → `6.0.47`.
- **Banner**: `gnoboot v0.4.3: …` → `gnoboot v0.5.0: …` (`msg_pre`
  UTF-16LE digits at char positions 11/13).
- **`tests/ovmf_smoke.sh` default `EXPECT`**: matches the new banner.

### Wire compatibility

**No struct version bump.** boot_info magic `'AGNO'`, struct version `2`,
struct_size `0x78`, and all field offsets are unchanged from 0.4.x — these
fields were reserved at those offsets since v0.1.0; v0.5.0 just stops
passing `0`. A kernel that doesn't read them is unaffected; a kernel that
does sees real values when the corresponding ESP file / ACPI table exists.

### Consumer status (cross-repo)

gnoboot deliberately **leads its consumer**. As of agnos 1.40.x the kernel
does **not** yet read these fields: `core/initrd.cyr` mounts a synthetic
INDR image from a fixed `0x6000`, there is no cmdline parser, and
`acpi_init()` only runs the legacy BIOS scan. Wiring the kernel to read
`boot_info` (and settling the initramfs format end-to-end) is a separate
agnos-side follow-on; this release makes the data available at the contract.

### Verified

- `tests/verify_pe.sh` PASS — PE32+ EFI Application, Subsystem `0x000A`,
  NX_COMPAT, no RELOCS_STRIPPED.
- `tests/ovmf_smoke.sh` PASS — `"gnoboot v0.5.0: handing off to kernel"`
  observed on ConOut under qemu + OVMF; the new pre-EBS fills run (OVMF
  RSDP captured into `0x38`; absent initramfs/cmdline → benign `0`) and
  the boot reaches handoff unchanged.
- EFI `ud2 ud2` byte-scan clean (cyrius v6.0.46 guard).
- Adversarial multi-lens review: GUID byte-order, struct offsets, and
  MS-x64 `fncallN` arities all independently re-derived and confirmed;
  the only findings were the robustness caps now folded in.

## [0.4.3] — 2026-05-28

Toolchain-pin release. Advances the `cyrius.cyml [package].cyrius` pin from
`6.0.1` to `6.0.14`, resolving the manifest-vs-wrapper drift the cycc emits as
a `toolchain drift` warning. No source-logic change beyond the banner version
bump; the binary rebuilds clean and both gates pass.

### Changed

- **`cyrius.cyml` toolchain pin**: `6.0.1` → `6.0.14`. cycc on the build host
  is already 6.0.14; the pin now matches, clearing the snapshot drift warning.
- **Banner**: `gnoboot v0.4.2: handing off to kernel` → `gnoboot v0.4.3: …`.
  UTF-16LE byte at character position 13 (the second digit in 'v0.4.2')
  updated `0x32` → `0x33` in `src/main.cyr` `msg_pre`.
- **`tests/ovmf_smoke.sh` default `EXPECT`**: `"gnoboot v0.4.2: …"` →
  `"gnoboot v0.4.3: …"` to match the new banner.

### Wire compatibility

**No struct version bump.** boot_info magic `'AGNO'`, struct version `2`,
struct_size `0x78`, field offsets — all unchanged from 0.4.0/0.4.1/0.4.2.
The SetMode-bounce code from 0.4.2 is retained as-is (no new lever; see the
[Unreleased] signpost). Wire format identical.

### Verified

- `tests/verify_pe.sh` PASS — DOS magic, PE sig, COFF Char (no RELOCS_STRIPPED),
  Subsystem `0x000A`, DllChar NX_COMPAT.
- `tests/ovmf_smoke.sh` PASS — `"gnoboot v0.4.3: handing off to kernel"`
  observed on ConOut under qemu + OVMF.

## [0.4.2] — 2026-05-20 — **FALSIFIED on iron Attempt 78 (2026-05-20)**

> **Iron result**: No flicker observed on VGA or HDMI; Quiet Boot banded-glyph signature identical to Attempt 77 (0.4.1). Per the pre-bound decision tree below ("If iron shows no flicker, that's a tell that the firmware is also eliding the different-mode bounce"), archaemenid's AMD Zen UEFI firmware elides the different-mode SetMode bounce in addition to the same-mode form falsified at Attempt 74. The OSDev #57150 recipe — that *the work of switching modes* flips the scanout buffer to linear regardless of mode diff — does not generalize to this firmware. Honest caveat: gnoboot 0.4.2 does not stamp `rc_a` from the bounce-mode SetMode (see `src/main.cyr:383`), so CMOS alone can't distinguish (a) bounce ran with both calls elided, vs (b) firmware rejected `bounce_mode = 1` and fell back to the same-mode call. Both routes have the same destination — GOP SetMode at gnoboot post-FB-read time isn't a viable lever on this firmware — so resolving (a) vs (b) doesn't change the next move. Per `feedback_no_instrumentation_means_no_instrumentation`, adding the stamp slot is off-table.
>
> **Disposition**: 0.4.2 stays released and shipped — the bounce code itself is well-formed, the falsification is of the *firmware-side workaround hypothesis*, not of the implementation. boot_info wire format unchanged across 0.4.0/0.4.1/0.4.2. Quiet Boot legibility moves out of the gnoboot-side lever space; if/when re-prioritized, the next channel for the H2 (FB-layer divergence) hypothesis is kernel-side direct DCN pipe reprogram (Linux `drivers/gpu/drm/amd/display/` analog — multi-kiloline, deferred). See `agnosticos/docs/development/iron-nuc-zen-log.md` § Attempt 78 for the full falsification record.

Transient SetMode-bounce release. Replaces 0.4.1's `SetMode(gop, cur_mode)` ("same-mode re-arm") with a two-call bounce: `SetMode(gop, bounce_mode)` → `SetMode(gop, cur_mode)`. Targets the surviving Quiet Boot ON garbled-glyph residue from Attempt 77 (iron 2026-05-20) on archaemenid, where 0.4.1's same-mode call was falsified — firmware elides same-mode SetMode as a no-op, no CRTC reprogram happens, and the scanout buffer stays in whatever non-linear / DCC-compressed state the BGRT logo path left it in. Per OSDev forum #57150 the linear flip is a side effect of the *mode-switch work*, not of any geometry diff; bouncing to a different mode and back forces the firmware to do real work that can't be elided, ending at the same final geometry the kernel was already prepared for.

### Changed

- **`SetMode` call in `efi_main` step 10c** expanded from a single `fncall2(fn_setmode, gop_p, cur_mode)` to a guarded two-call bounce:
  - `bounce_mode = 0` (or `1` when `cur_mode == 0`) — mode 0 is conventionally the lowest-res fallback every GOP implementation exposes, most likely to force a real CRTC reprogram.
  - `max_mode <= 1` (single-mode firmware) falls through to the 0.4.1 same-mode call — known-falsified but harmless, diagnostically equivalent.
  - First `SetMode(gop, bounce_mode)` failure (`EFI_UNSUPPORTED` / `EFI_DEVICE_ERROR`) falls back to a same-mode call so the firmware has a chance to reset to a known state.
  - Second `SetMode(gop, cur_mode)` failure leaves the display at `bounce_mode`; the post-SetMode geometry re-read at line 360+ captures whatever's actually live so `boot_info` reflects the true landed mode (no kernel-side panic, no inconsistent state, just degraded resolution).
- **`max_mode` read** moved from post-SetMode geometry re-read up to immediately after `cur_mode` (needed to gate the bounce branch). All other field reads (`mode_inf`, `fb_phys`, `fb_size`, `fb_w`, `fb_h`, `pf`, `ppl`) stay post-SetMode where 0.4.1 placed them.
- **Banner**: `gnoboot v0.4.1: handing off to kernel` → `gnoboot v0.4.2: handing off to kernel`. UTF-16LE byte at character position 13 (the second digit in 'v0.4.1') updated `0x31` → `0x32`.
- **`tests/ovmf_smoke.sh` default `EXPECT`**: `"gnoboot v0.4.1: …"` → `"gnoboot v0.4.2: …"` to match the new banner.

### Falsifies

- **0.4.1's same-mode SetMode hypothesis.** UEFI 2.10 §11.9.1.2 doesn't *require* firmware to elide same-mode SetMode, but archaemenid's AMD Zen iGPU firmware does in practice — confirmed by Attempt 74 iron (no visual change post-call) and aligned with OSDev #57150's observation that the linear flip is downstream of *the mode-switch work*, not of mode parameter changes. The 0.4.1 release notes claimed Linux `efifb.c` / EDK2 `GraphicsConsoleDxe` / FreeBSD `framebuffer.c` precedent for the same-mode form — those references actually motivate "SetMode is required before trusting FrameBufferBase" but don't pin down whether same-mode or different-mode SetMode is the operative pattern. 0.4.2 picks different-mode.

### Visible side effect

A real mode switch causes the display to flicker briefly during boot — through `bounce_mode` (typically 640×480 or similar low-res) and back to `cur_mode`. Acceptable; documents itself as the new expected boot signature. If iron shows no flicker, that's a tell that the firmware is also eliding the different-mode bounce.

### Wire compatibility

**No struct version bump.** boot_info magic `'AGNO'`, struct version `2`, struct_size `0x78`, field offsets — all unchanged from 0.4.0/0.4.1. The bounce is gnoboot-internal and invisible to the kernel-side ABI. Wire format identical.

### Decisive outcome shape (pre-bound iron decision tree)

- **Quiet Boot legible end-to-end at 2560×1440 after the bounce**: H2 confirmed, durable workaround. Close 1.30.12. Tag this release.
- **Quiet Boot still banded, identical signature to Attempt 77**: bounce is also being elided or the divergence is deeper than per-mode state (e.g., DCC compression is set per-buffer, not per-mode). Escalates to kernel-side DCN reprogram (deferred multi-kiloline work).
- **Quiet Boot banded, *different* signature**: bounce changed scanout state but didn't fully fix it; new artifact pattern may suggest tile-format vs DCC distinction.
- **Display ends at unexpected resolution**: second SetMode failed; iron post-mortem reads `boot_info.fb_mode_current` to learn the actual landed mode.
- **VGA-spec path regression**: bounce broke the previously-working VGA-spec path. Revert to 0.4.1; bounce isn't viable on this firmware; escalate directly to DCN reprogram.

### References

- OSDev forum thread #57150 — *"EFI GOP lying about screen resolution?"* — names the AMD tiled/DCC scanout mechanism and the mode-switch-work-flips-linear observation that motivates the bounce form.
- EDK2 `MdeModulePkg/Universal/Console/GraphicsConsoleDxe` — uses GOP `Blt()` rather than direct FB writes; `Blt()` unavailable post-EBS to gnoboot, hence the SetMode-driven workaround.
- Linux `drivers/gpu/drm/amd/display/` (DCN init) — kernel-side scanout reprogramming reference impl; the deferred fallback if the bounce is also falsified.
- `freebsd/drm-kmod` issue #60 — confirms upstream consensus that firmware-left state on AMD iGPUs at GOP handoff is untrustable for direct CPU writes.
- Iron Attempt 74 (`agnosticos/docs/development/iron-nuc-zen-log.md`) — falsified the 0.4.1 same-mode form.
- Iron Attempt 77 (same file) — research pass that identified the bounce variant as the next untried lever; H1 (renderer math) + H3 (font layout) falsified by code audit, H2 (FB-layer divergence) supported by prior art.

## [0.4.1] — 2026-05-19

Scanout re-arm release. Adds an explicit `gop->SetMode(gop, cur_mode)` call between GOP capture and ExitBootServices, forcing the firmware display controller to re-establish the CRTC scanout pipe pointing at `FrameBufferBase` before the kernel takes over paint. Targets the archaemenid Quiet Boot ON garbled-glyph residue that survived Attempt 73 (Burn A) — geometry was correct, BAR placement was identifiable, MTRR + PCI audits had ground to compute on, but the kernel was painting to a `FrameBufferBase` the display controller wasn't actually scanning from. The kernel-side audit results from 0.4.0 now sink to CMOS (no serial cable on iron), so a single iron burn answers both "does SetMode close the bug" and "what MTRR/PCI delta did we see."

### Added

- **GOP `SetMode(gop, cur_mode)` call** in `efi_main` step 10c, immediately after capturing `cur_mode` and before any boot_info field writes. Reads the SetMode fn pointer at `gop+0x08` (UEFI 2.10 §11.9.1, `EFI_GRAPHICS_OUTPUT_PROTOCOL.SetMode` member offset) and invokes it via `fncall2(fn_setmode, gop_p, cur_mode)`. Setting the current mode is the minimal-risk variant — no resolution change, just forces firmware to re-arm scanout. Return value intentionally ignored: capture fields stay valid as fallback if SetMode is rejected by firmware. Pattern sourced from Linux `drivers/video/fbdev/efifb.c::efifb_setup` (treats `FrameBufferBase` as authoritative only after explicit `SetMode`), EDK2 `MdeModulePkg/Universal/Console/GraphicsConsoleDxe` (uses the `Blt` service rather than direct framebuffer writes for the same scanout-divergence reason), and FreeBSD `stand/efi/loader/framebuffer.c` (documents AMD APU breakage absent `SetMode`).

### Changed

- **Capture order reshuffled.** `mode_inf` / `max_mode` / `fb_phys` / `fb_size` / `fb_w` / `fb_h` / `pf` / `ppl` reads now happen *after* the `SetMode` call. UEFI 2.10 §11.9.1.2 permits firmware to reallocate the FB BAR and relocate the `Mode->Info` structure pointer on a `SetMode` invocation; reading first and then calling `SetMode` would leave the captured values pointing at the pre-`SetMode` state. The reshuffle keeps `cur_mode` read pre-`SetMode` (the argument needed for the call) and everything else post-`SetMode`.

- **Banner**: `gnoboot v0.4.0: handing off to kernel` → `gnoboot v0.4.1: handing off to kernel`. UTF-16LE byte at character position 13 (the second '0' in 'v0.4.0') updated `0x30` → `0x31`.

- **`tests/ovmf_smoke.sh` default `EXPECT`**: `"gnoboot v0.4.0: …"` → `"gnoboot v0.4.1: …"` to match the new banner.

### Wire compatibility

**No struct version bump.** boot_info magic `'AGNO'`, struct version `2`, struct_size `0x78`, field offsets — all unchanged from 0.4.0. The SetMode call is gnoboot-internal and invisible to the kernel-side ABI. Wire format identical.

### References

- UEFI 2.10 §11.9.1 — `EFI_GRAPHICS_OUTPUT_PROTOCOL.SetMode` definition + scanout side effects
- Linux `drivers/video/fbdev/efifb.c::efifb_setup` — canonical pattern for "treat FrameBufferBase as scanout-authoritative only after SetMode"
- EDK2 `MdeModulePkg/Universal/Console/GraphicsConsoleDxe` — `Blt()`-based avoidance of direct FB writes
- FreeBSD `stand/efi/loader/framebuffer.c` — AMD APU breakage caveat
- Burn-A iron result write-up in `agnosticos/docs/development/iron-nuc-zen-log.md` § Attempt 73 — falsifications and the scanout-divergence diagnosis that motivated this release

## [0.4.0] — 2026-05-19

`FrameBufferSize` capture release. Adds the third GOP field gnoboot was dropping — `Mode->FrameBufferSize` (UEFI 2.10 §11.9.1, offset 0x20 of `EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE`) — so the agnos kernel can WC-remap the firmware-authoritative FB extent instead of computing `pitch * height` and hoping the BAR matches. Lands as part of the Attempt 73 audit-driven repair bundle targeting the archaemenid Quiet Boot ON garbled-glyph residue from Attempt 72 (geometry CMOS capture showed clean `pitch=width*4 BGRX`, falsifying pitch-padding + pf-≥-2 hypotheses; BAR-placement / BAR-extent divergence is the surviving candidate this release helps close).

### Added

- **GOP `Mode->FrameBufferSize` capture** at `boot_info+0x68` (u64, little-endian). Reads from `gop->Mode->FrameBufferSize` (offset 0x20 of the `EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE` struct) — the authoritative byte-extent of the framebuffer BAR per UEFI 2.10 §11.9.1 ("amount of memory required to hold the frame buffer"). Stamped in the existing GOP-locate block at `efi_main` step 10c, pre-EBS, alongside `fb_phys` / `fb_pitch` / etc. Companion to the kernel-side `fb_size_or_fallback()` accessor that prefers this value over the legacy computed `pitch * height` for WC-remap range selection.

- **Inline struct layout comment** in `src/main.cyr` extended to document the new field and call out the wire-version rationale.

### Changed

- **Boot-info struct size**: `112 (0x70)` → `120 (0x78)`. END tag relocates from offset `0x68` → `0x70`. Wire version stays **v2** because no consumer walks the tag stream — agnos kernel reads inlined fields at fixed offsets only, and the END move is invisible to fixed-offset readers. Pre-Attempt-73 agnos kernels reading `load64(boot_info+0x68)` under a v2-without-size gnoboot would have hit the END tag's zero; the kernel-side `fb_size_or_fallback()` falls back to `pitch * height` on zero — backward-compatible.

- **`boot_info[14]` → `boot_info[15]`**: array sizing follows the struct-size bump (14 × 8 = 112 → 15 × 8 = 120 bytes).

- **Banner**: `gnoboot v0.3.0: handing off to kernel` → `gnoboot v0.4.0: handing off to kernel`. UTF-16LE byte at position 22 updated (0x33 → 0x34).

- **`tests/ovmf_smoke.sh` default `EXPECT`**: `"gnoboot v0.3.0: …"` → `"gnoboot v0.4.0: …"` to match the new banner.

### References

- UEFI 2.10 §11.9.1 — `EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE.FrameBufferSize` definition
- Linux `drivers/firmware/efi/libstub/screen_info.c` — canonical `FrameBufferSize` capture in the EFI stub
- FreeBSD `stand/efi/loader/framebuffer.c::efi_find_framebuffer` — same field honored
- Attempt 73 prep block in `agnosticos/docs/development/iron-nuc-zen-log.md` — full repair audit

## [0.3.0] — 2026-05-19

FB-handoff diagnostic-extension release. Captures the two GOP fields gnoboot was previously dropping (`Mode->Mode` and `Mode->MaxMode`) so the agnos kernel can see which GOP mode the firmware selected — the load-bearing input for diagnosing the archaemenid quiet-boot vs VGA-spec divergence (Attempt 71: VGA-spec passes, Quiet Boot still returns the Attempt-33 garbled-glyph signature; `pf`-aware-PixelFormat hypothesis falsified). Also pins to cycc 6.0.1 directly (clears the v5.11.x→v6.0.0 toolchain-drift warning, picks up 6.0.1's UEFI-emit `fncallN` patch — see `agnosticos/docs/development/issues/2026-05-19-cycc-6.0.0-uefi-fncall-ud2-emit.md` for the bug write-up that motivated the 6.0.1 cut).

### Added

- **GOP `Mode->Mode` capture** at `boot_info+0x60` (u32, little-endian). Reads from `gop->Mode->Mode` (offset 0x04 of the `EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE` struct) — which mode the firmware actually booted with. Stamped in the existing GOP-locate block at `efi_main` step 10c, pre-EBS.

- **GOP `Mode->MaxMode` capture** at `boot_info+0x64` (u32, little-endian). Reads from `gop->Mode->MaxMode` (offset 0x00) — how many modes the firmware enumerates total. Helps distinguish "firmware exposes 1 mode only — no mode-set capability" from "firmware ran QueryMode iteration internally and picked a winner."

- **Inline struct layout comment** in `src/main.cyr` extended to document the two new fields and call out the reserved-slot overlay rationale.

- **`docs/architecture/001-sovereign-handoff-contract.md`** updated end-to-end. Was documenting the original v1/80 B layout (pre-v0.1.0 canary); now reflects the actual v2/112 B wire with `fb_phys` / `fb_pitch` / `fb_width` / `fb_height` / `fb_pf` inlined at `0x48-0x60` plus the new `fb_mode_current` / `fb_mode_max` overlay at `0x60-0x68`. Struct size note in body prose corrected from "80 B" to "112 B."

### Changed

- **Banner**: `gnoboot v0.2.0: handing off to kernel` → `gnoboot v0.3.0: handing off to kernel`. UTF-16LE bytes in `msg_pre` updated; one byte changes (0x32 → 0x33 at position 22).

- **`cyrius.cyml` pin**: `cyrius = "5.11.59"` → `"6.0.1"`. Picks up 6.0.1's UEFI-emit `fncallN` regression patch (cycc 6.0.0 had silently emitted `ud2 ud2` sentinels in place of `call` instructions at every `fncallN` site under `CYRIUS_TARGET_EFI=1`; the `CYRIUS_TARGET_EFI → CYRIUS_TARGET_WIN` predefine implication that `lib/fnptr.cyr`'s MS-x64 ABI branch depends on didn't survive the cc5 → cycc rename ceremony, so the body never emit'd). Drift warning cleared.

- **`tests/ovmf_smoke.sh` default `EXPECT`**: `"gnoboot v0.2.0: …"` → `"gnoboot v0.3.0: …"` to match the new banner.

### Wire compatibility

**No struct version bump.** `boot_info` magic `'AGNO'` unchanged; struct version field unchanged at `2`; struct_size unchanged at 112 B. The new fields at `0x60`/`0x64` overlay the previously-reserved u64 — v2 readers that don't know about the overlay see zeros there (the old reserved interpretation) and behave unchanged. Readers that DO know (agnos 1.30.12+) get the GOP mode #. RDI handoff contract, MS x64 → SysV ABI boundary at the kernel jump, ExitBootServices irrevocability — all preserved.

### Build

```
$ CYRIUS_TARGET_EFI=1 ~/.cyrius/bin/cyrius build src/main.cyr build/BOOTX64.EFI
compile src/main.cyr -> build/BOOTX64.EFI [x86_64]
note: 4 unreachable fns (0 bytes — set CYRIUS_DCE=1 to eliminate, CYRIUS_DCE_VERBOSE=1 to list)
OK
```

Binary size: **33,792 B** (was 32,768 B at 0.2.0; +1,024 B = the new capture + the extended layout comment block + cycc 6.0.1's slightly-different .text alignment). Zero `ud2` sentinels in `.text` (was 32 paired sentinels under the cycc 6.0.0 regression).

### Smoke

```
$ tests/ovmf_smoke.sh
PASS: "gnoboot v0.3.0: handing off to kernel" observed
```

End-to-end Path-C boot via `agnosticos/scripts/qemu-fb-smoke.sh` against `EXPECT="fb: mode="` also PASSES — the agnos kernel reads the new fields and emits `fb: mode=0/30 phys=0x80000000 pf=1 w=1920 h=1080 pitch=7680` on serial. Iron Attempt 72 (the two-boot VGA-spec vs Quiet Boot diff on archaemenid) is the next move; see `agnosticos/docs/development/iron-nuc-zen-log.md` § Attempt 72 prep.

## [0.2.0] — 2026-05-15

Iron-confirmed cleanup release. Booted to AGNOS shell on archaemenid (NUC AMD) under the cleanup-pass kernel; banner overlay is cosmetic only, handoff itself is verified. CMOS port-I/O diagnostic blocks moved to kernel-side `read-boot-log.sh` ground truth (kernel still stamps via raw asm); gnoboot becomes a slim handoff path with one tightened banner and shared failure-code surface.

### Changed

- **UEFI-output cleanup** (2026-05-15). Collapsed the 13 per-stage
  failure strings (`msg_li_f`, `msg_sfs_f`, … `msg_ebs_f`) into a
  single shared template `msg_fail = "gnoboot: fail @ XXXX\r\n"`
  plus a 13-entry `code_*` table. New `efi_fail(st, code)` helper
  patches the 4-char placeholder via one `store64` and prints — call
  sites went from `efi_print(st, &msg_XX_f); return 0;` to
  `efi_fail(st, &code_XX); return 0;`. ABI unchanged; binary stays
  within structural-gate envelope.

- **Banner tightened to `gnoboot v<VERSION>: handing off to kernel`**
  (2026-05-15). Drops the stale "step 7" framing carried over from
  the path-c bring-up. `tests/ovmf_smoke.sh` default `EXPECT` updated
  to match the new banner — the prior default
  (`gnoboot v0.1.0`) had silently diverged from the actual ConOut
  text and was failing on every run regardless of handoff correctness.
  Version string in `msg_pre` is hand-synced with `VERSION` at each
  release tag; release checklist updated to call this out.

- **Banner now lands on a cleared screen** (2026-05-15). Added
  `efi_clear(st)` helper (calls `ConOut->ClearScreen` via fncall1)
  invoked immediately before `efi_print(&msg_pre)`. Wipes the
  firmware splash + OVMF preamble so gnoboot's handoff line is the
  only thing on the framebuffer when control passes to the kernel.

### Removed

- **CMOS canary checkpoints** (2026-05-15). Stripped the five inline
  CMOS-port-I/O blocks at `efi_main` entry, post-`HandleProtocol`,
  post-ELF-load, pre-EBS, and post-EBS-immediately-pre-jmp. Each
  block wrote `CMOS[0x52] = <stage>` (and the entry block also wrote
  `CMOS[0x53] = 0xCD` as a presence magic) so a downstream Linux
  could `read-boot-log.sh` from battery-backed RTC RAM after a
  faulted reset. Diagnostic channel only — never load-bearing on the
  handoff. Boot-info struct ABI, magic (`0x41474E4F`), and
  RDI-convention all unchanged. GOP framebuffer capture is retained
  (v2 boot-info layout still inlines `fb_phys` / `fb_pitch` /
  `fb_width` / `fb_height` / `fb_pixel_format` at offsets 0x48-0x5C).

### Added

- **GOP framebuffer capture for Attempt 7 boot-canary** (2026-05-13).
  Attempt 6 on NUC AMD reproduced Attempt 5's symptom (step-7 line +
  blank + reset) — meaning the BSS-zero and EfiLoaderCode fixes below
  ran on iron and didn't change the outcome. Both highest-confidence
  hypotheses are ruled out; remaining hypotheses (inherited PT W^X,
  GDT divergence, CR0/CR4 state) can't be bisected without visibility
  into kernel-side execution, and no serial cable is yet attached.
  GOP capture lets the kernel's first instruction paint a visible
  canary stripe — see agnos `boot_shim.cyr` ELF64 path.

  Implementation: `LocateProtocol(EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID)`
  pre-EBS (Boot Service; must run before Step 12 `GetMemoryMap`
  refresh because any firmware call invalidates the map key).
  Copies `fb_phys`, `fb_pitch = ppl × 4`, `fb_width`, `fb_height`,
  `fb_pixel_format` from `gop->Mode` into inlined boot_info fields
  at offsets 0x48-0x5C. Pointers go dead post-EBS but the framebuffer
  physical base + geometry stay valid for the kernel's lifetime.
  Failure mode benign: if no GOP (text-mode/headless firmware),
  `fb_phys = 0` and the agnos canary's `JZ` skips the paint.

  Boot-info struct grows 80 → 112 bytes; version field bumps 1 → 2.
  Path-c doc § *Handoff protocol* updated to reflect the move from
  tag-stream (type=1) to inlined fields. Kernel walkers MUST NOT
  expect a framebuffer tag in the stream from v2 onward.

### Fixed

- **Iron-only triple-fault post-EBS** (gnoboot's first iron run —
  Attempt 5 / NUC AMD, 2026-05-13). Display showed "gnoboot 0.1 step 7:
  Jumping to kernel..." (cosmetically on the same line as the firmware
  splash because the splash didn't `\r\n`-terminate), then blank screen
  + reset. QEMU OVMF still booted the kernel through 17 init checkpoints
  to `Activating scheduler...` — divergence isolated to two gnoboot
  assumptions that held under OVMF but not under AMD Zen UEFI:
  1. **BSS gap not zeroed.** `main.cyr` read only `p_filesz` bytes
     into `p_paddr` and never zeroed `[p_filesz, p_memsz)` (64 KB for
     agnos 1.30.0). UEFI 2.x § 7.2 states `AllocatePages` returns
     undefined memory contents; QEMU OVMF happened to return zeroes,
     real firmware leaves POST/EFI scratch. Kernel `.bss` globals read
     garbage on iron, triple-fault at first reference. Fix: byte-loop
     `store8(addr, 0)` over the gap right after the segment read and
     ELF-magic verify. No new stdlib dep (gnoboot stays `[deps] stdlib = []`).
  2. **MemoryType 2 (EfiLoaderData) → 1 (EfiLoaderCode).** Strict-W^X
     firmware NX-marks LoaderData pages — jump to 0x1000A8 in a
     LoaderData page faults silently on iron; OVMF executes from
     LoaderData regardless. EfiLoaderCode tells firmware "this is
     executable" so NX stays clear in the inherited post-EBS page
     tables. One-byte change at the `bs->AllocatePages` call.

  Both fixes shipped in Attempt 6 — no improvement on iron (same
  symptom as Attempt 5). Hypotheses #1 and #2 ruled out; see *Added*
  above for the next bisection step.
  `tests/ovmf_smoke.sh` still PASS on QEMU OVMF (kernel reaches
  `Activating scheduler...`).
  Diagnosis logged in `agnosticos/docs/development/iron-nuc-zen-log.md`
  § *Attempt 5* and § *Attempt 6*.


## [0.1.0] — 2026-05-13

First gnoboot release. AGNOS sovereign UEFI bootloader, Cyrius-native,
replaces GRUB on the boot path. Loads the AGNOS kernel from the ESP,
builds a sovereign boot-info struct, calls `ExitBootServices`, jumps
to kernel entry with `RDI = &boot_info`.

Verified end-to-end on QEMU OVMF: gnoboot delivers the AGNOS kernel
through its boot_shim into kernel-side init (banner + 9 further
init lines through `Page tables: 1024MB mapped` print post-EBS).
Iron Attempt 5 on the NUC AMD is the remaining validation pass.

Brought forward to MVP-critical 2026-05-13 after GRUB's multiboot2-EFI
relocator was found to write to its own `.text` and fault under
modern strict-W^X UEFI (see `agnosticos/docs/development/iron-nuc-zen-log.md`
§ *Diagnosis 2 — 2026-05-13 GRUB relocator W^X* for the forensic
trail and `agnosticos/docs/development/path-c-sovereign-uefi.md` for
the plan).

### Added

- UEFI Application entry via cyrius 5.11.53's `fn efi_main(handle, st)`
  convention. Cyrius's auto-trampoline at `.text+0x339` saves the
  firmware-supplied `RCX` (ImageHandle) and `RDX` (SystemTable) into
  callee-saved `R14`/`R15`, runs gvar inits, restores into RCX/RDX,
  and calls `efi_main` with MS x64 ABI.
- ESP file access via `bs->HandleProtocol(handle, &LI_GUID)` →
  `bs->HandleProtocol(LI->DeviceHandle, &SFS_GUID)` →
  `sfs->OpenVolume` → `root->Open("\boot\agnos", READ, 0)` →
  `file->Read`. All five firmware calls via `lib/fnptr.cyr`'s
  MS-x64 `fncallN` branches (which fire under
  `CYRIUS_TARGET_EFI=1` via the v5.11.52 TARGET_WIN co-predefine).
- ELF64 kernel load: read 64-byte header, parse `e_phoff`, read
  56-byte PT_LOAD program header, `bs->AllocatePages(AllocateAddress,
  EfiLoaderData, pages, &p_paddr)` at the kernel's fixed
  `p_paddr = 0x100000`, `file->Read(file, &filesz, p_paddr)` writes
  segment data directly to physical memory. ELF-magic read-back
  verifies the load.
- Sovereign boot-info struct (80 bytes, layout in
  `agnosticos/docs/development/path-c-sovereign-uefi.md` § Handoff):
  magic `0x41474E4F ('AGNO')`, version 1, struct_size 80, memmap
  pointer/count/entsize, EFI SystemTable pointer, END tag at
  offset `0x48`. Built statically with a byte-array literal
  (cyrius 5.11.51) plus runtime `store32`/`store64` fills.
- `bs->GetMemoryMap` × 2 (informational + fresh-key right before
  EBS) into a 16 KB cyrius global buffer. The second call's
  `mm_key` is what `ExitBootServices(handle, mm_key)` requires.
- `bs->ExitBootServices(handle, mm_key)` — point of no return.
  After EBS, ConOut is gone; any further diagnostic is via the
  kernel's own COM1 UART output captured by QEMU `-serial stdio`.
- Inline-asm jump to kernel entry at `0x1000A8` with
  `RDI = &boot_info` (SysV arg 0): `mov rdi, rax; mov eax, 0x1000A8;
  jmp rax`. Cyrius's `var p = &boot_info` emits the
  `movabs rax, &boot_info` immediately before, leaving the
  destination in RAX for the asm.

### Tooling

- `tests/verify_pe.sh` — fast structural gate. Verifies DOS magic
  at 0x00, PE signature at 0x40, COFF Characteristics 0x0022 (no
  RELOCS_STRIPPED) at 0x56, Subsystem 0x000A (EFI_APPLICATION) at
  0x9C, DllCharacteristics NX_COMPAT bit set at 0x9E. Runs without
  QEMU.
- `tests/ovmf_smoke.sh` — runtime end-to-end gate. Builds a 64 MB
  GPT disk with ESP at 1 MiB, copies `build/BOOTX64.EFI` to
  `\EFI\BOOT\BOOTX64.EFI` and (optionally) the agnos kernel build
  to `\boot\agnos`, boots under qemu-system-x86_64 + OVMF, asserts
  the expected banner appears on the firmware ConOut serial.
  Cross-distro OVMF path probing (Arch `edk2-ovmf` + Ubuntu
  `ovmf`); graceful SKIP if `qemu-system-x86_64`, `parted`,
  `mtools`, or OVMF firmware files are missing.
- `.github/workflows/ci.yml` — installs cyrius (canonical
  `install.sh` + post-install smoke per the agnos pattern), builds
  with `CYRIUS_TARGET_EFI=1`, runs both gates on `ubuntu-latest`
  with `ovmf parted mtools qemu-system-x86` apt-installed, uploads
  `BOOTX64.EFI` as a build artifact.
- `.github/workflows/release.yml` — triggered on `v?X.Y.Z` tags.
  CI gate first; then version-verifies `VERSION` against the tag,
  builds, structural-gates, stages release artifacts
  (`BOOTX64.EFI` + `gnoboot-X.Y.Z-x86_64-efi.efi` + `SHA256SUMS`),
  publishes to a GitHub release with auto-generated notes via
  `softprops/action-gh-release@v2`.

### Cross-repo dependencies

- **cyrius 5.11.53** — pinned in `cyrius.cyml`. v0.1.0 specifically
  needs:
    - **5.11.51** — byte-array literal `var foo[N] = { 0x.., ... };`
    - **5.11.52** — `fn efi_main(handle, st)` convention + cyrius
      auto-predefines `CYRIUS_TARGET_WIN` alongside
      `CYRIUS_TARGET_EFI` (so `lib/fnptr.cyr`'s MS-x64 fncallN
      branches fire under TARGET_EFI).
    - **5.11.53** — hotfix for v5.11.52's entry-save REX prefix
      (was emitting `mov rsi, r9; mov rdi, r10` instead of
      `mov r14, rcx; mov r15, rdx` — gnoboot agent caught the bug
      hours after 5.11.52 ship; fix landed same-day).
- **agnos 1.30.0** — pairs with gnoboot v0.1.0. Kernel ABI break:
  entry contract switched from multiboot2's `RBX = MBI ptr` to
  sovereign-struct's `RDI = &boot_info`. The 3-byte asm change is
  in `kernel/arch/x86_64/mbi.cyr` (`mov [rax], rbx` →
  `mov [rax], rdi`); the kernel still just stashes the pointer,
  doesn't yet read it.

### Upstream issues filed

Gnoboot's bring-up surfaced four cyrius issues, three of which
landed in the v5.11.51–v5.11.53 cycle:

1. **UEFI Application emit mode** (filed → cyrius 5.11.49).
   Adds `_TARGET_EFI_APPLICATION` flag gated by
   `CYRIUS_TARGET_EFI=1`: PE32+ with subsystem 0xA, no Win32
   imports, populated `.reloc`, RELOCS_STRIPPED cleared.
   `cyrius/docs/development/issues/archived/2026-05-13-gnoboot-uefi-application-emit.md`.
2. **Byte-array literal syntax** (filed → cyrius 5.11.51).
   `var foo[N] = { 0x.., 0x.., ... };` for compile-time-known
   UTF-16LE strings, EFI GUIDs, sovereign-struct static init.
   `cyrius/docs/development/issues/archived/2026-05-13-gnoboot-byte-array-literal.md`.
3. **`fn efi_main(handle, st)` convention** (filed → cyrius 5.11.52).
   Auto-emits the firmware-entry trampoline. Cyrius scans `fn_names`
   for `efi_main\0` and emits save / restore / call sequence around
   the standard gvar-inits flow.
   `cyrius/docs/development/issues/archived/2026-05-13-gnoboot-efi-main-convention.md`.
4. **cyrius-lsp byte-array-literal recognition** (filed; pending,
   candidate for 5.11.54+). LSP still emits a parse-error
   diagnostic on `var foo[N] = { ... }` even though `cc5` accepts
   it — likely the LSP wasn't rebuilt against the v5.11.51
   frontend. Diagnostic noise only; doesn't affect builds.
   `cyrius/docs/development/issues/2026-05-13-gnoboot-lsp-byte-array-literal.md`.

### Known limitations

- **AGNOS kernel stalls past `Page tables: 1024MB mapped`** under
  the UEFI + gnoboot boot path. Under the legacy
  `qemu-system-x86_64 -kernel` path the kernel reached
  `Memory isolation: PASS` / `Userland exec complete` /
  `KASLR: pmm_next_free=N`. The two paths differ in pre-handoff
  environment (UEFI's GDT + identity-mapped page tables + NX bits
  vs. the kernel's own boot-shim setup under `-kernel`). The
  kernel-side init survives 10 checkpoints — the stall is post-
  page-tables. Not a gnoboot bug: handoff is verified correct
  (banner + 9 lines print *after* `ExitBootServices`). Tracked in
  `agnos/docs/development/state.md` § *Open investigation — kernel
  hang post-page-tables under UEFI+gnoboot*; expected to land in
  the next agnos sub-arc.
- **Iron Attempt 5 (NUC AMD) not yet exercised.** v0.1.0 is verified
  on QEMU OVMF emulation only. The iron test path is full
  `scripts/install-usb.sh` re-provision (via the agnosticos repo)
  + NUC AMD reboot. Tracked in
  `agnosticos/docs/development/iron-nuc-zen-log.md`.
- **Cyrius-lsp diagnostic noise** on every save of `src/main.cyr`:
  `[Line 1:1] expected ';', got '='`. LSP is misreading the
  byte-array literal syntax; build is unaffected. Pending upstream
  rebuild (see *Upstream issues filed* #4).

### Development notes

A handful of bisection findings that drove the source's current
shape — useful for the next gnoboot contributor; not strict release
content.

- **Top-level `kernel;` mode emit order**: `var X = expr;` at the
  top level of a `kernel;` source is a *global with deferred
  initializer*, not an inline statement. Cyrius emits intervening
  `asm` blocks BEFORE the `&expr` lea, so the agnos-shim
  `var p = &foo; asm { mov [rax], rdx }` register-capture pattern
  silently fails at top level (RAX is junk; capture writes to
  random memory). The pattern works **inside a fn body** — locals
  ARE inline. gnoboot's "Step 4a probe" originally claimed PASS
  from this pattern; Step 4's disassembly later revealed the
  capture was a no-op and the post-capture print only worked
  because it used firmware-preserved RDX directly. After the
  cyrius 5.11.52 `fn efi_main` convention landed, the pattern
  became irrelevant — cyrius auto-emits the entry trampoline.
- **Cyrius internal fn-call ABI under `_TARGET_EFI_APPLICATION` is
  MS x64**, not SysV — verified via `objdump`. Callee prologue
  saves RCX/RDX (not RDI/RSI) to local slots. This contradicts
  `lib/fnptr.cyr`'s longstanding SysV comment, which predates the
  TARGET_EFI work. Under v5.11.52+ cyrius predefines
  `CYRIUS_TARGET_WIN` alongside `CYRIUS_TARGET_EFI` so the
  TARGET_WIN MS-x64 branches in `fnptr.cyr` fire — `fncallN` does
  the right thing under TARGET_EFI without per-target plumbing.
- **Byte-array literal `[N]` capacity** is `N × 8` bytes (cyrius's
  array-slot semantic). For UTF-16LE messages, `N = ceil((chars+1)*2 / 8)`.
  Cyrius reports overflow errors with a line number that points
  *near* — sometimes one or two lines before — the first
  overflowing array; not always the array itself. Two early
  overflows (`msg_li_fail` at 18 B in N=2=16 cap, `msg_sfs_fail`
  at 20 B) were misread as a different array failing because the
  reported line was a blank line. Re-look at the next overflow
  encountered.
- **OVMF requires GPT-disk-with-ESP** for the
  `\EFI\BOOT\BOOTX64.EFI` removable-boot path to resolve. A raw
  FAT image gets `BdsDxe: failed to load Boot0002: Not Found`.
  `tests/ovmf_smoke.sh` builds the canonical layout: 64 MB image
  + GPT label + single FAT32 ESP partition at 1 MiB + `esp on`
  flag.
- **`AllocatePages` at `AllocateAddress = 0x100000`** works under
  OVMF (firmware reserves below 1 MB but not at the 1 MB mark
  itself). `EfiLoaderData` MemoryType lets us write to the
  allocated pages during boot services time; W^X "no-execute"
  enforcement only bites at execution-time (didn't affect our
  load — and didn't affect the post-EBS jump to 0x1000A8 either,
  since the kernel ran far enough to print 10 init lines).
- **`ExitBootServices` map-key invalidation**: any firmware
  service call (including `efi_print` via ConOut) between
  `GetMemoryMap` and `ExitBootServices` invalidates the
  `mm_key`. gnoboot calls `GetMemoryMap` once informationally
  early, then re-calls it immediately before `ExitBootServices`
  with no intervening firmware calls. The fresh key passes.
