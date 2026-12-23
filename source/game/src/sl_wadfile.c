// Game data file mapped into memory: lumps are used in place, so the pages
// belong to the file cache and the kernel can drop them when memory is short.
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <string.h>
#include "w_file.h"
#include "z_zone.h"

extern wad_file_class_t posix_wad_file;

static wad_file_t *map_open(char *path)
{
    struct stat st;
    void *p;
    wad_file_t *w;
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return NULL;
    if (fstat(fd, &st) || st.st_size == 0) { close(fd); return NULL; }
    p = mmap(NULL, st.st_size, PROT_READ | PROT_WRITE, MAP_PRIVATE, fd, 0);
    close(fd);
    if (p == MAP_FAILED) return NULL;
    w = Z_Malloc(sizeof *w, PU_STATIC, 0);
    w->file_class = &posix_wad_file;
    w->mapped = p;
    w->length = st.st_size;
    return w;
}

static void map_close(wad_file_t *w)
{
    munmap(w->mapped, w->length);
    Z_Free(w);
}

static size_t map_read(wad_file_t *w, unsigned int off, void *buf, size_t len)
{
    if (off >= w->length) return 0;
    if (len > w->length - off) len = w->length - off;
    memcpy(buf, w->mapped + off, len);
    return len;
}

wad_file_class_t posix_wad_file = { map_open, map_close, map_read };
