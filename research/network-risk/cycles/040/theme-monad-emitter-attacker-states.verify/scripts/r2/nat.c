// R2 harness: map the load segments of the shipped libmonad_execution.so into this process, apply only the
// relocations that point back into the library, and call its 256 bit arithmetic routines on the real processor.
// No constructor of the library runs. Calls that would leave the library land in a trap.
// usage: nat <lib> <udiv> <umod> <mulmod> <addmod> <sdiv> <smod> [poke_addr poke_byte]   (hex addresses from readelf -Ws)
// stdin: records of 1 op byte + 4 x 32 byte little endian operands; stdout: 32 byte results.
#define _GNU_SOURCE
#include <elf.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static void trap(void) { static const char m[] = "TRAP: call left the library\n"; (void)!write(2, m, sizeof m - 1); _exit(3); }
typedef void (*f3)(uint64_t *, const uint64_t *, const uint64_t *);
typedef void (*f4)(uint64_t *, const uint64_t *, const uint64_t *, const uint64_t *);

int main(int argc, char **argv) {
    if (argc < 8) return 2;
    int fd = open(argv[1], O_RDONLY);
    if (fd < 0) { perror("open"); return 2; }
    Elf64_Ehdr eh;
    if (pread(fd, &eh, sizeof eh, 0) != sizeof eh) return 2;
    Elf64_Phdr ph[32];
    if (eh.e_phnum > 32) return 2;
    if (pread(fd, ph, eh.e_phnum * sizeof(Elf64_Phdr), eh.e_phoff) != (ssize_t)(eh.e_phnum * sizeof(Elf64_Phdr))) return 2;
    uint64_t top = 0;
    for (int i = 0; i < eh.e_phnum; i++)
        if (ph[i].p_type == PT_LOAD && ph[i].p_vaddr + ph[i].p_memsz > top) top = ph[i].p_vaddr + ph[i].p_memsz;
    top = (top + 0xfff) & ~0xfffULL;
    uint8_t *base = mmap(NULL, top, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (base == MAP_FAILED) { perror("mmap"); return 2; }
    Elf64_Dyn *dyn = NULL;
    for (int i = 0; i < eh.e_phnum; i++) {
        if (ph[i].p_type == PT_LOAD) {
            uint64_t done = 0;
            while (done < ph[i].p_filesz) {
                ssize_t r = pread(fd, base + ph[i].p_vaddr + done, ph[i].p_filesz - done, ph[i].p_offset + done);
                if (r <= 0) { perror("pread"); return 2; }
                done += r;
            }
        } else if (ph[i].p_type == PT_DYNAMIC) dyn = (Elf64_Dyn *)(base + ph[i].p_vaddr);
    }
    Elf64_Rela *rela = NULL, *jmprel = NULL; uint64_t relasz = 0, pltsz = 0; Elf64_Sym *sym = NULL;
    for (Elf64_Dyn *d = dyn; d && d->d_tag != DT_NULL; d++) {
        if (d->d_tag == DT_RELA) rela = (Elf64_Rela *)(base + d->d_un.d_ptr);
        if (d->d_tag == DT_RELASZ) relasz = d->d_un.d_val;
        if (d->d_tag == DT_JMPREL) jmprel = (Elf64_Rela *)(base + d->d_un.d_ptr);
        if (d->d_tag == DT_PLTRELSZ) pltsz = d->d_un.d_val;
        if (d->d_tag == DT_SYMTAB) sym = (Elf64_Sym *)(base + d->d_un.d_ptr);
    }
    unsigned long nrel = 0, nint = 0, next = 0;
    for (int pass = 0; pass < 2; pass++) {
        Elf64_Rela *r = pass ? jmprel : rela; uint64_t n = (pass ? pltsz : relasz) / sizeof(Elf64_Rela);
        for (uint64_t i = 0; r && i < n; i++) {
            uint32_t type = ELF64_R_TYPE(r[i].r_info), si = ELF64_R_SYM(r[i].r_info);
            uint64_t *where = (uint64_t *)(base + r[i].r_offset);
            if (type == R_X86_64_RELATIVE) { *where = (uint64_t)base + r[i].r_addend; nrel++; }
            else if (type == R_X86_64_JUMP_SLOT || type == R_X86_64_GLOB_DAT || type == R_X86_64_64) {
                if (sym[si].st_shndx != SHN_UNDEF) { *where = (uint64_t)base + sym[si].st_value + (type == R_X86_64_64 ? r[i].r_addend : 0); nint++; }
                else { *where = (type == R_X86_64_JUMP_SLOT) ? (uint64_t)trap : 0; next++; }
            }
        }
    }
    uint64_t addr[6];
    for (int i = 0; i < 6; i++) addr[i] = strtoull(argv[2 + i], NULL, 16);
    if (argc >= 10) { uint64_t a = strtoull(argv[8], NULL, 16); base[a] = (uint8_t)strtoul(argv[9], NULL, 16); }
    for (int i = 0; i < eh.e_phnum; i++)
        if (ph[i].p_type == PT_LOAD && (ph[i].p_flags & PF_X)) {
            uint64_t s = ph[i].p_vaddr & ~0xfffULL, e = (ph[i].p_vaddr + ph[i].p_memsz + 0xfff) & ~0xfffULL;
            if (mprotect(base + s, e - s, PROT_READ | PROT_EXEC)) { perror("mprotect"); return 2; }
        }
    fprintf(stderr, "mapped %lu bytes, relative relocs %lu, internal symbol relocs %lu, external (trapped or zero) %lu\n", (unsigned long)top, nrel, nint, next);
    static uint8_t rec[1 + 128];
    uint64_t a[4] __attribute__((aligned(32))), b[4] __attribute__((aligned(32))), c[4] __attribute__((aligned(32))), out[4] __attribute__((aligned(32)));
    unsigned long count = 0;
    while (fread(rec, 1, sizeof rec, stdin) == sizeof rec) {
        memcpy(a, rec + 1, 32); memcpy(b, rec + 33, 32); memcpy(c, rec + 65, 32);
        out[0] = out[1] = out[2] = out[3] = 0xdeadbeefdeadbeefULL;
        int op = rec[0];
        if (op == 2 || op == 3) ((f4)(base + addr[op]))(out, a, b, c);
        else ((f3)(base + addr[op]))(out, a, b);
        fwrite(out, 1, 32, stdout); count++;
    }
    fprintf(stderr, "ran %lu cases\n", count);
    return 0;
}
