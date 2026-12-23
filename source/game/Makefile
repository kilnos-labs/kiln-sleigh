# Sleigh the Demons. "make" builds build/sleigh and data/sleigh.wad.
# The engine is copied from UPSTREAM and gets patches/*.patch (list in patches/series).
UPSTREAM ?= ../upstream/doomgeneric/doomgeneric
CC ?= gcc
CFLAGS ?= -O2 -g
ALL_CFLAGS = $(CFLAGS) -std=gnu11 -fno-strict-aliasing -fwrapv -ffunction-sections -fdata-sections \
  -DNORMALUNIX -DLINUX -D_DEFAULT_SOURCE -D_GNU_SOURCE -DFEATURE_SOUND -DHAVE_MMAP -DCMAP256 \
  -DDOOMGENERIC_RESX=320 -DDOOMGENERIC_RESY=200 -I$(B)/engine -Isrc
B ?= build
ENGINE = dummy am_map doomdef doomstat dstrings d_event d_items d_iwad d_loop d_main d_mode d_net \
  f_finale f_wipe g_game hu_lib hu_stuff info i_cdmus i_endoom i_joystick i_input i_scale i_sound \
  i_system i_timer memio m_argv m_bbox m_cheat m_config m_controls m_fixed m_menu m_misc m_random \
  p_ceilng p_doors p_enemy p_floor p_inter p_lights p_map p_maputl p_mobj p_plats p_pspr p_saveg \
  p_setup p_sight p_spec p_switch p_telept p_tick p_user r_bsp r_data r_draw r_main r_plane r_segs \
  r_sky r_things sha1 sounds statdump st_lib st_stuff s_sound tables v_video wi_stuff w_checksum \
  w_file w_file_stdc w_main w_wad z_zone doomgeneric
OURS = $(basename $(notdir $(wildcard src/sl_*.c)))
ifdef HUNT
ENGINE := $(filter-out z_zone,$(ENGINE))
EXTRA = $(B)/o/z_check.o
endif
OBJ = $(EXTRA) $(ENGINE:%=$(B)/o/%.o) $(OURS:%=$(B)/o/%.o)

all: $(B)/sleigh
$(B)/sleigh: $(OBJ)
	$(CC) $(CFLAGS) -Wl,--gc-sections -o $@ $(OBJ) -lm
$(B)/engine/.stamp: patches/series $(wildcard patches/*.patch) src/level_names.h
	rm -rf $(B)/engine && mkdir -p $(B)/engine $(B)/o
	cp $(UPSTREAM)/*.[ch] $(B)/engine/
	set -e; while read p; do [ -z "$$p" ] || patch -s -p1 -d $(B)/engine < patches/$$p; done < patches/series
	touch $@
$(ENGINE:%=$(B)/o/%.o): $(B)/o/%.o: $(B)/engine/.stamp
	$(CC) $(ALL_CFLAGS) -w -c $(B)/engine/$*.c -o $@
$(B)/o/sl_%.o: src/sl_%.c src/sl.h $(B)/engine/.stamp
	$(CC) $(ALL_CFLAGS) -Wall -Wextra -Wno-unused-parameter -c $< -o $@
$(B)/o/z_check.o: tests/z_check.c $(B)/engine/.stamp
	$(CC) $(ALL_CFLAGS) -c $< -o $@
clean:
	rm -rf $(B)
.PHONY: all clean
