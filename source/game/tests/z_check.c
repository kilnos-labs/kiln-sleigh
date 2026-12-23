// Stands in for the engine's memory pool in test builds. Every block is its own
// malloc, so the sanitizer sees reads and writes past a block and after it was freed.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "doomtype.h"
#include "i_system.h"
#include "z_zone.h"

typedef struct block { struct block *next, *prev; void **user; int tag, size; } block_t;
#define HEAD 48                            // keeps the data aligned to 16
static block_t *list[PU_NUM_TAGS];

void Z_Init(void) {}
static block_t *of(void *p) { return (block_t *)((char *)p - HEAD); }
static void link_(block_t *b) { b->prev = NULL; b->next = list[b->tag]; if (b->next) b->next->prev = b; list[b->tag] = b; }
static void unlink_(block_t *b) { if (b->prev) b->prev->next = b->next; else list[b->tag] = b->next; if (b->next) b->next->prev = b->prev; }

void *Z_Malloc(int size, int tag, void *user)
{
    block_t *b = malloc(HEAD + size);
    if (!b || tag < 0 || tag >= PU_NUM_TAGS || tag == PU_FREE) abort();
    memset((char *)b + HEAD, 0xa5, size);  // no luck with old zeros
    b->tag = tag; b->size = size; b->user = user;
    link_(b);
    if (user) *(void **)user = (char *)b + HEAD;
    return (char *)b + HEAD;
}
void Z_Free(void *p) { block_t *b = of(p); unlink_(b); if (b->user) *b->user = NULL; free(b); }
void Z_FreeTags(int lo, int hi) { for (; lo <= hi && lo < PU_NUM_TAGS; lo++) while (list[lo]) Z_Free((char *)list[lo] + HEAD); }
void Z_DumpHeap(int a, int b) { (void)a; (void)b; }
void Z_FileDumpHeap(FILE *f) { (void)f; }
void Z_CheckHeap(void) {}
void Z_ChangeTag2(void *p, int tag, char *f, int l) { block_t *b = of(p); (void)f; (void)l; unlink_(b); b->tag = tag; link_(b); }
void Z_ChangeUser(void *p, void **u) { of(p)->user = u; *u = p; }
int Z_FreeMemory(void) { return 1 << 24; }
unsigned int Z_ZoneSize(void) { return 1 << 24; }
