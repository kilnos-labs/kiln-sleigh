// sleighd: the root part of the "sleigh" plugin. It lends the touch screen
// to the game and always gives it back to HelixScreen.
//
// It sleeps on a Unix socket (/run/sleigh/sock, group klipper) until the
// plugin's Moonraker part connects. One connection is one session:
//   -> start [a b c d e f]   the touch calibration, six numbers
//   -> k                     still here (at least every 30 s)
//   -> g TEXT                TEXT goes to the game
//   -> stop | kill           end the game (kill: without a grace period)
//   <- state NAME            starting, running, restoring, idle
//   <- g TEXT                a line from the game
//   <- end REASON            why the session ended
// Nothing else is accepted, and no text from the socket reaches a shell, a
// path or a command line (the six numbers are parsed and printed again).
//
// In a session it stops HelixScreen with its own init script, opens
// /dev/fb0 and the touch panel, and runs the game as user klipper with those
// files already open. The session ends when the game ends for any reason,
// says nothing for 10 s, the connection closes, or HelixScreen is started by
// somebody else. Then HelixScreen is started again.
//
// Two processes watch each other: when the main one is killed, the guard
// restores the screen and takes its place; a killed guard is replaced. The
// game gets SIGKILL from the kernel when its parent dies. Nothing is
// written outside /run, so a power-cycle starts as always.
//
// usage: sleighd start | stop | run      GPL-2.0, see LICENSE.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <math.h>
#include <poll.h>
#include <pwd.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifdef SLEIGH_TEST                      // tests: everything under $SLEIGH_ROOT
static char pathbuf[24][400];
static const char *P(const char *p)
{
	static int n;
	const char *r = getenv("SLEIGH_ROOT");
	char *b = pathbuf[n++ % 24];
	snprintf(b, sizeof pathbuf[0], "%s%s", r ? r : "/nonexistent", p);
	return b;
}
#else
#define P(p) (p)
#endif
#define RUN "/run/sleigh"
#define SOCK RUN "/sock"
#define PIDF RUN "/pid"
#define GAMELOG RUN "/game.log"
#define HELIX_RC "/etc/init.d/S70helixscreen"
#define HELIX_PID "/var/run/helixscreen.pid"
#define HELIX_EXE "/usr/lib/helixscreen/bin/helix-screen"
#define PLUGIN "/data/ad5x/plugins/sleigh"
#define GAME PLUGIN "/bin/sleigh"
#define SAVE "/home/klipper/printer_data/sleigh"
#ifndef PORT
#define PORT "8495"
#endif

#define HEARTBEAT_MS 10000
#define START_MS 20000                  // the first line may take longer
#define KEEPALIVE_MS 30000
#define TERM_MS 700
#define LOG_MAX (64 * 1024)
#define LINE_MAX_ 200

// Shared by the main process and the guard, survives either's death
struct shared {
	volatile int active;            // the screen is ours, or is being taken
	volatile int restore;           // HelixScreen ran before
	volatile pid_t game;
	volatile unsigned long long game_start;
};
static struct shared *sh;
static pid_t guard_pid;
static int guard_pipe = -1;             // the guard sees it close
static int lfd = -1, cfd = -1, gfd = -1, outfd = -1, logfd = -1;
static int fbfd = -1, touchfd = -1;
static volatile sig_atomic_t quit, child;
static size_t logged;

static long long now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}
static void ms_sleep(int ms)
{
	struct timespec t = { ms / 1000, ms % 1000 * 1000000L };
	nanosleep(&t, NULL);
}
static void say(const char *f, ...)
{
	va_list a;
	va_start(a, f);
	fputs("sleighd: ", stderr); vfprintf(stderr, f, a); fputc('\n', stderr);
	va_end(a);
}
static void on_sig(int s) { if (s == SIGCHLD) child = 1; else quit = 1; }

static void signals(int ours)
{
	struct sigaction sa = { .sa_handler = ours ? on_sig : SIG_DFL };
	sigset_t none;
	sigemptyset(&none);
	sigaction(SIGTERM, &sa, NULL); sigaction(SIGINT, &sa, NULL);
	sigaction(SIGHUP, &sa, NULL);  sigaction(SIGCHLD, &sa, NULL);
	signal(SIGPIPE, ours ? SIG_IGN : SIG_DFL);
	sigprocmask(SIG_SETMASK, &none, NULL);
}

// ---- small helpers for processes -------------------------------------------

static long read_pid(const char *path)
{
	char b[32] = "";
	int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
	ssize_t n;
	if (fd < 0) return 0;
	n = read(fd, b, sizeof b - 1);
	close(fd);
	return n > 0 ? strtol(b, NULL, 10) : 0;
}
// The process runs this program (a deleted or replaced file counts too)
static int runs(long pid, const char *exe)
{
	char l[64], b[512];
	ssize_t n;
	size_t k = strlen(exe);
	if (pid <= 1) return 0;
	snprintf(l, sizeof l, "/proc/%ld/exe", pid);
	n = readlink(l, b, sizeof b - 1);
	if (n < 0) return 0;
	b[n] = 0;
	return !strncmp(b, exe, k) && (!b[k] || b[k] == ' ');
}
static unsigned long long start_time(long pid)
{
	char l[64], b[1024], *p;
	unsigned long long t = 0;
	int fd, i;
	ssize_t n;
	snprintf(l, sizeof l, "/proc/%ld/stat", pid);
	if ((fd = open(l, O_RDONLY | O_CLOEXEC)) < 0) return 0;
	n = read(fd, b, sizeof b - 1);
	close(fd);
	if (n <= 0) return 0;
	b[n] = 0;
	if (!(p = strrchr(b, ')'))) return 0;
	for (i = 0, p++; *p && i < 20; p++) if (*p == ' ') i++;
	sscanf(p, "%llu", &t);
	return t;
}
static long helix(void)
{
	long p = read_pid(P(HELIX_PID));
	return runs(p, P(HELIX_EXE)) ? p : 0;
}

// Runs HelixScreen's init script with a clean environment
static int helix_rc(const char *what)
{
	static char *env[8];
	int st = -1, n = 0;
	long long end = now_ms() + 25000;
	pid_t p;
	env[n++] = "PATH=/usr/sbin:/usr/bin:/sbin:/bin";
	env[n++] = "HOME=/root"; env[n++] = "LANG=C";
#ifdef SLEIGH_TEST
	static char r[420];
	snprintf(r, sizeof r, "SLEIGH_ROOT=%s", getenv("SLEIGH_ROOT"));
	env[n++] = r;
#endif
	env[n] = NULL;
	p = fork();
	if (!p) {
		const char *rc = P(HELIX_RC);
		int z = open("/dev/null", O_RDWR);
		dup2(z, 0); dup2(z, 1); dup2(z, 2);
		for (int i = 3; i < 64; i++) close(i);
		signals(0);
		setsid();
		if (chdir("/")) _exit(126);
		execle("/bin/sh", "sh", rc, what, (char *)NULL, env);
		_exit(127);
	}
	if (p < 0) return -1;
	for (;;) {
		pid_t r = waitpid(p, &st, WNOHANG);
		if (r == p) return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
		if (r < 0 && errno != EINTR) return -1;
		if (now_ms() > end) { kill(p, SIGKILL); waitpid(p, NULL, 0); return -1; }
		ms_sleep(20);
	}
}

static void write_str(const char *path, const char *s)
{
	int fd = open(path, O_WRONLY | O_CLOEXEC);
	if (fd < 0) return;
	if (write(fd, s, strlen(s)) < 0) {}
	close(fd);
}
// HelixScreen may have been asleep: panel on, backlight on
static void light_up(void)
{
	char d[500], f[800], b[32];
	struct dirent *e;
	DIR *dir;
	int fd;
	ssize_t n;
	snprintf(d, sizeof d, "%s", P("/sys/class/backlight"));
	if (!(dir = opendir(d))) return;
	while ((e = readdir(dir))) {
		if (e->d_name[0] == '.') continue;
		snprintf(f, sizeof f, "%s/%s/bl_power", d, e->d_name);
		write_str(f, "0");
		snprintf(f, sizeof f, "%s/%s/brightness", d, e->d_name);
		if ((fd = open(f, O_RDONLY | O_CLOEXEC)) < 0) continue;
		n = read(fd, b, sizeof b - 1); close(fd);
		b[n > 0 ? n : 0] = 0;
		if (atoi(b) > 0) continue;
		char m[800];
		snprintf(m, sizeof m, "%s/%s/max_brightness", d, e->d_name);
		if ((fd = open(m, O_RDONLY | O_CLOEXEC)) < 0) continue;
		n = read(fd, b, sizeof b - 1); close(fd);
		b[n > 0 ? n : 0] = 0;
		if (atoi(b) > 0) write_str(f, b);
	}
	closedir(dir);
}

static void fb_black(void)
{
	struct fb_fix_screeninfo f;
	void *m;
	if (fbfd < 0 || ioctl(fbfd, FBIOGET_FSCREENINFO, &f)) return;
	m = mmap(NULL, f.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
	if (m == MAP_FAILED) return;
	memset(m, 0, f.smem_len);
	munmap(m, f.smem_len);
}

// ---- give the screen back --------------------------------------------------

static void kill_game(int grace)
{
	pid_t g = sh->game;
	long long end;
	if (g > 1 && start_time(g) == sh->game_start && sh->game_start) {
		kill(g, grace ? SIGTERM : SIGKILL);
		end = now_ms() + (grace ? TERM_MS : 2000);
		while (now_ms() < end && start_time(g) == sh->game_start) {
			if (waitpid(g, NULL, WNOHANG) == g) break;
			ms_sleep(10);
		}
		if (start_time(g) == sh->game_start) { kill(g, SIGKILL); waitpid(g, NULL, 0); }
	}
	waitpid(g > 1 ? g : -2, NULL, WNOHANG);
	sh->game = 0; sh->game_start = 0;
}

static void restore(void)
{
	int i, k;
	if (fbfd < 0 && sh->active) fbfd = open(P("/dev/fb0"), O_RDWR | O_CLOEXEC);
	fb_black();
	if (touchfd >= 0) { ioctl(touchfd, EVIOCGRAB, 0); close(touchfd); touchfd = -1; }
	if (fbfd >= 0) { close(fbfd); fbfd = -1; }
	for (i = 0; sh->restore && i < 5; i++) {
		if (!helix()) helix_rc("start");
		// still there after two seconds: it runs
		for (k = 0; k < 20 && (k < 5 || helix()); k++) ms_sleep(100);
		if (helix()) break;
		say("the touch screen did not start, attempt %d", i + 1);
		helix_rc("stop");               // a stale pid file
		ms_sleep(1000);
	}
	sh->active = 0;
}

// ---- the guard ---------------------------------------------------------------

static void be_main(void);

static void start_guard(void)
{
	int p[2];
	char c;
	ssize_t n;
	if (guard_pipe >= 0) close(guard_pipe);
	guard_pipe = -1;
	if (pipe2(p, O_CLOEXEC)) return;
	guard_pid = fork();
	if (guard_pid < 0) { close(p[0]); close(p[1]); return; }
	if (guard_pid) { close(p[0]); guard_pipe = p[1]; return; }
	// The guard: asleep in read() until the main process says bye or dies
	close(p[1]);
	setsid();                               // not in the main one's group
	if (cfd >= 0) close(cfd);
	if (gfd >= 0) close(gfd);
	if (outfd >= 0) close(outfd);
	if (lfd >= 0) close(lfd);
	if (logfd >= 0) close(logfd);
	if (fbfd >= 0) close(fbfd);
	if (touchfd >= 0) close(touchfd);
	cfd = gfd = outfd = lfd = logfd = fbfd = touchfd = -1;
	signal(SIGTERM, SIG_IGN); signal(SIGINT, SIG_IGN); signal(SIGHUP, SIG_IGN);
	signal(SIGCHLD, SIG_DFL);
	prctl(PR_SET_NAME, "sleighd-guard");
	while ((n = read(p[0], &c, 1)) < 0 && errno == EINTR) {}
	close(p[0]);
	if (n == 1) _exit(0);
	say("the main process is gone, taking over");
	if (sh->active) { kill_game(0); restore(); }
	guard_pid = 0; quit = 0;
	prctl(PR_SET_NAME, "sleighd");
	be_main();
	_exit(0);
}

static void guard_check(void)
{
	int st;
	if (guard_pid > 0 && waitpid(guard_pid, &st, WNOHANG) == guard_pid) {
		guard_pid = 0;
		if (!quit) { say("the guard is gone, new one"); start_guard(); }
	}
}

// ---- a session -----------------------------------------------------------------

static void tell(const char *f, ...)
{
	char b[LINE_MAX_ + 64];
	va_list a;
	int n;
	if (cfd < 0) return;
	va_start(a, f);
	n = vsnprintf(b, sizeof b - 1, f, a);
	va_end(a);
	if (n < 0) return;
	if (n > (int)sizeof b - 2) n = sizeof b - 2;
	b[n++] = '\n';
	if (send(cfd, b, n, MSG_DONTWAIT | MSG_NOSIGNAL) < 0) {}
}

#define BIT(a, i) ((a)[(i) / (8 * sizeof(long))] >> ((i) % (8 * sizeof(long))) & 1)
static int open_touch(void)
{
	char p[64];
	for (int i = 0; i < 16; i++) {
		unsigned long ab[ABS_MAX / (8 * sizeof(long)) + 1] = { 0 }, ke[KEY_MAX / (8 * sizeof(long)) + 1] = { 0 };
		int fd;
		snprintf(p, sizeof p, "/dev/input/event%d", i);
		fd = open(P(p), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
		if (fd < 0) continue;
#ifdef SLEIGH_TEST
		struct stat st;                 // a FIFO stands in for the touch panel
		if (!fstat(fd, &st) && S_ISFIFO(st.st_mode)) return fd;
#endif
		if (ioctl(fd, EVIOCGBIT(EV_ABS, sizeof ab), ab) >= 0 && ioctl(fd, EVIOCGBIT(EV_KEY, sizeof ke), ke) >= 0
		    && BIT(ab, ABS_X) && BIT(ab, ABS_Y) && BIT(ke, BTN_TOUCH)) {
			if (ioctl(fd, EVIOCGRAB, 1)) say("the touch panel could not be reserved");
			return fd;
		}
		close(fd);
	}
	return -1;
}

static int open_screen(void)
{
	struct fb_var_screeninfo v;
	fbfd = open(P("/dev/fb0"), O_RDWR | O_CLOEXEC);
	if (fbfd < 0) return -1;
#ifdef SLEIGH_TEST
	if (ioctl(fbfd, FBIOGET_VSCREENINFO, &v)) return 0;     // a plain file
#else
	if (ioctl(fbfd, FBIOGET_VSCREENINFO, &v)) return -1;
#endif
	if (v.xres != 800 || v.yres != 480 || (v.bits_per_pixel != 16 && v.bits_per_pixel != 32)) return -1;
	ioctl(fbfd, FBIOBLANK, FB_BLANK_UNBLANK);
	v.xoffset = v.yoffset = 0;              // the game draws the first page
	ioctl(fbfd, FBIOPAN_DISPLAY, &v);
	light_up();
	fb_black();
	return 0;
}

static void cloexec_off(int fd) { fcntl(fd, F_SETFD, 0); }

static int start_game(const char *cal)
{
	int s[2], o[2];
	pid_t me = getpid(), p;
	struct passwd *pw = getpwnam("klipper");
#ifdef SLEIGH_TEST
	if (!pw) pw = getpwuid(getuid());
#endif
	if (!pw || (!pw->pw_uid && getuid() == 0)) return -1;
	if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0, s)) return -1;
	if (pipe2(o, O_CLOEXEC | O_NONBLOCK)) { close(s[0]); close(s[1]); return -1; }
	p = fork();
	if (!p) {
		char *av[32], a1[16], a2[16], a3[16];
		static char home[600], c2[160];
		char *env[5] = { "PATH=/usr/bin:/bin", home, "LANG=C", NULL, NULL };
		int n = 0, z = open("/dev/null", O_RDONLY);
		struct rlimit core = { 0, 0 }, files = { 64, 64 };
		// fixed numbers above everything open here, then 3, 4, 5
		int f = fcntl(fbfd, F_DUPFD, 40), t = touchfd >= 0 ? fcntl(touchfd, F_DUPFD, 40) : -1, c = fcntl(s[1], F_DUPFD, 40);
		dup2(z, 0); dup2(o[1], 1); dup2(o[1], 2);
		dup2(f, 3); if (t >= 0) dup2(t, 4); else close(4);
		dup2(c, 5);
		for (int i = 6; i < 128; i++) close(i);
		cloexec_off(3); if (t >= 0) cloexec_off(4);
		cloexec_off(5);
		signals(0);
		setsid();
		setrlimit(RLIMIT_CORE, &core); setrlimit(RLIMIT_NOFILE, &files);
		setpriority(PRIO_PROCESS, 0, 15);
		syscall(SYS_ioprio_set, 1, 0, 3 << 13);         // idle class
		write_str("/proc/self/oom_score_adj", "800");
		if (getuid() == 0 && (setgroups(0, NULL) || setgid(pw->pw_gid) || setuid(pw->pw_uid) || !setuid(0))) _exit(120);
		prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
		prctl(PR_SET_PDEATHSIG, SIGKILL);
		if (getppid() != me) _exit(121);
		umask(022);
		// from here on it is an ordinary program of user klipper
		mkdir(P(SAVE), 0755);
		snprintf(home, sizeof home, "HOME=%s", P(SAVE));
		if (chdir(P(SAVE))) _exit(122);
#ifdef SLEIGH_TEST
		static char r[420];
		snprintf(r, sizeof r, "SLEIGH_ROOT=%s", getenv("SLEIGH_ROOT"));
		env[3] = r;
#endif
		av[n++] = "sleigh"; av[n++] = "-iwad"; av[n++] = (char *)P(PLUGIN "/data/sleigh.wad");
		av[n++] = "-bind"; av[n++] = "0.0.0.0"; av[n++] = "-port"; av[n++] = PORT;
		av[n++] = "-web"; av[n++] = (char *)P(PLUGIN "/web");
		av[n++] = "-home"; av[n++] = (char *)P(SAVE);
		snprintf(a1, sizeof a1, "fd:3"); av[n++] = "-screen"; av[n++] = a1;
		if (t >= 0) {
			snprintf(a2, sizeof a2, "fd:4"); av[n++] = "-touch"; av[n++] = a2;
			if (*cal) { snprintf(c2, sizeof c2, "%s", cal); av[n++] = "-touchcal"; av[n++] = c2; }
		}
		snprintf(a3, sizeof a3, "fd:5"); av[n++] = "-ctl"; av[n++] = a3;
		av[n] = NULL;
		execve(P(GAME), av, env);
		_exit(123);
	}
	close(s[1]); close(o[1]);
	if (p < 0) { close(s[0]); close(o[0]); return -1; }
	sh->game_start = start_time(p); sh->game = p;
	gfd = s[0]; outfd = o[0]; logged = 0;
	unlink(P(GAMELOG));
	logfd = open(P(GAMELOG), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0644);
	return 0;
}

struct lines { char b[1024]; size_t n; };
// -> 1 and one line in out, 0 no full line, -1 closed or nonsense
static int line_in(int fd, struct lines *l, char *out, size_t max)
{
	char *e = memchr(l->b, '\n', l->n);
	size_t k;
	if (!e) {
		ssize_t r = recv(fd, l->b + l->n, sizeof l->b - l->n, MSG_DONTWAIT);
		if (r == 0) return -1;
		if (r < 0) return errno == EAGAIN || errno == EINTR ? 0 : -1;
		l->n += r;
		e = memchr(l->b, '\n', l->n);
		if (!e) return l->n == sizeof l->b ? -1 : 0;
	}
	k = e - l->b;
	if (k >= max) return -1;
	memcpy(out, l->b, k); out[k] = 0;
	l->n -= k + 1;
	memmove(l->b, e + 1, l->n);
	for (char *p = out; *p; p++) if ((unsigned char)*p < 32 || (unsigned char)*p > 126) *p = '?';
	return 1;
}

static int parse_cal(const char *s, char *out, size_t max)
{
	double v[6];
	char *e;
	int i;
	for (i = 0; i < 6; i++) {
		v[i] = strtod(s, &e);
		if (e == s || !isfinite(v[i]) || fabs(v[i]) > 1e6) return -1;
		s = e;
	}
	while (*s == ' ') s++;
	if (*s) return -1;
	snprintf(out, max, "%.6f %.6f %.6f %.6f %.6f %.6f", v[0], v[1], v[2], v[3], v[4], v[5]);
	return 0;
}

static void drain_log(void)
{
	char b[1024];
	ssize_t n;
	while (outfd >= 0 && (n = read(outfd, b, sizeof b)) > 0)
		if (logfd >= 0 && logged < LOG_MAX) { if (write(logfd, b, n) > 0) logged += n; }
}

static void close_fd(int *fd) { if (*fd >= 0) close(*fd); *fd = -1; }

static const char *take_screen(void)
{
	long h = helix(), k;
	int i;
	sh->restore = h != 0;
	sh->active = 1;                         // from here on it must come back
	if (h) {
		helix_rc("stop");
		for (i = 0; i < 60 && runs(h, P(HELIX_EXE)); i++) ms_sleep(50);
		if (runs(h, P(HELIX_EXE))) {
			kill(h, SIGKILL);
			for (i = 0; i < 40 && runs(h, P(HELIX_EXE)); i++) ms_sleep(50);
		}
		k = helix();
		if (k) return "screen_busy";
	}
	if (open_screen()) return "no_screen";
	touchfd = open_touch();
	return NULL;
}

// One connection, from accept to the screen being back
static void session(void)
{
	struct lines in = { .n = 0 }, gin = { .n = 0 };
	char l[LINE_MAX_], cal[160] = "";
	const char *why = NULL;
	int r, grace = 1, started = 0, st;
	long long last_k = now_ms(), last_g = 0, last_h = 0, t;
	pid_t g;

	while (!why) {
		struct pollfd p[3] = { { cfd, POLLIN, 0 }, { gfd, POLLIN, 0 }, { outfd, POLLIN, 0 } };
		if (quit) { why = "stopped"; break; }
		poll(p, 3, started ? 500 : 5000);
		if (child) { child = 0; guard_check(); }
		drain_log();
		while (!why && (r = line_in(cfd, &in, l, sizeof l))) {
			last_k = now_ms();
			if (r < 0) { why = "gone"; break; }
			if (!strcmp(l, "k")) continue;
			if (!strcmp(l, "stop")) why = "stopped";
			else if (!strcmp(l, "kill")) { why = "stopped"; grace = 0; }
			else if (!strncmp(l, "g ", 2) && started) {
				size_t n = strlen(l + 2);
				l[2 + n] = '\n';
				if (send(gfd, l + 2, n + 1, MSG_DONTWAIT | MSG_NOSIGNAL) < 0) {}
			} else if (!strncmp(l, "start", 5) && (!l[5] || l[5] == ' ') && !started) {
				if (l[5] && parse_cal(l + 6, cal, sizeof cal)) { why = "bad_calibration"; break; }
				tell("state starting");
				if ((why = take_screen())) break;
				if (quit) break;
				if (start_game(cal)) { why = "no_game"; break; }
				started = 1;
				last_g = now_ms() + START_MS - HEARTBEAT_MS;
				last_k = now_ms();
			} else why = "bad_command";
		}
		if (!started || why) {
			if (now_ms() - last_k > KEEPALIVE_MS) why = "no_answer";
			continue;
		}
		while ((r = line_in(gfd, &gin, l, sizeof l)) == 1) {
			if (started == 1) { started = 2; tell("state running"); }
			last_g = now_ms();
			tell("g %s", l);
		}
		t = now_ms();
		g = sh->game;
		if (g > 0 && waitpid(g, &st, WNOHANG) == g) {
			sh->game = 0; sh->game_start = 0;
			if (WIFEXITED(st) && !WEXITSTATUS(st)) why = "exit";
			else {
				say("the game ended with %s %d", WIFSIGNALED(st) ? "signal" : "code", WIFSIGNALED(st) ? WTERMSIG(st) : WEXITSTATUS(st));
				why = "crashed";
			}
		} else if (t - last_g > HEARTBEAT_MS) { why = "hung"; grace = 0; }
		else if (t - last_k > KEEPALIVE_MS) why = "no_answer";
		else if (t - last_h > 1000) { last_h = t; if (helix()) why = "screen_taken"; }
	}
	if (sh->active) {
		tell("state restoring");
		kill_game(grace);
		drain_log();
		close_fd(&gfd); close_fd(&outfd); close_fd(&logfd);
		restore();
		tell("state idle");
	}
	tell("end %s", why ? why : "stopped");
	say("session over: %s", why ? why : "stopped");
	close_fd(&cfd);
}

// ---- main ------------------------------------------------------------------------

static int listen_here(void)
{
	struct sockaddr_un a = { .sun_family = AF_UNIX };
	struct group *g = getgrnam("klipper");
	mkdir(P(RUN), 0755);
	snprintf(a.sun_path, sizeof a.sun_path, "%s", P(SOCK));
	unlink(a.sun_path);
	lfd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
	umask(0117);
	if (lfd < 0 || bind(lfd, (struct sockaddr *)&a, sizeof a) || listen(lfd, 2)) { say("socket: %s", strerror(errno)); return -1; }
	umask(022);
	if (g && getuid() == 0 && lchown(a.sun_path, 0, g->gr_gid)) return -1;
	return 0;
}

static void be_main(void)
{
	char b[24];
	int fd;
	signals(1);
	if (listen_here()) exit(1);
	fd = open(P(PIDF), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644);
	if (fd >= 0) { snprintf(b, sizeof b, "%d\n", getpid()); if (write(fd, b, strlen(b)) < 0) {} close(fd); }
	start_guard();
	while (!quit) {
		struct pollfd p = { lfd, POLLIN, 0 };
		poll(&p, 1, 60000);              // a signal just before poll() waits this long at most
		if (child) { child = 0; guard_check(); }
		if (quit) break;
		cfd = accept4(lfd, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
		if (cfd >= 0) session();
	}
	unlink(P(SOCK)); unlink(P(PIDF)); unlink(P(GAMELOG));
	if (guard_pipe >= 0 && write(guard_pipe, "q", 1) < 0) {}
	if (guard_pid > 0) waitpid(guard_pid, NULL, 0);
	rmdir(P(RUN));
	exit(0);
}

static long main_pid(void)
{
	char self[512];
	ssize_t n = readlink("/proc/self/exe", self, sizeof self - 1);
	long p = read_pid(P(PIDF));
	if (n < 0) return 0;
	self[n] = 0;
	return p != getpid() && runs(p, self) ? p : 0;
}

int main(int argc, char **argv)
{
	const char *c = argc == 2 ? argv[1] : "";
	long p = main_pid();
	int i;
	if (!strcmp(c, "stop")) {
		if (!p) return 0;
		kill(p, SIGTERM);
		for (i = 0; i < 400 && main_pid(); i++) ms_sleep(100);
		return main_pid() ? 1 : 0;
	}
	if (strcmp(c, "start") && strcmp(c, "run")) { fprintf(stderr, "usage: sleighd start | stop | run\n"); return 2; }
	if (p) return 0;
	umask(022);
	if (chdir("/")) return 1;
	sh = mmap(NULL, sizeof *sh, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
	if (sh == MAP_FAILED) return 1;
	if (!strcmp(c, "start")) {
		pid_t k = fork();
		if (k < 0) return 1;
		if (k) { for (i = 0; i < 50 && !main_pid(); i++) ms_sleep(100); return main_pid() ? 0 : 1; }
		setsid();
		int z = open("/dev/null", O_RDWR);
		dup2(z, 0); dup2(z, 1); dup2(z, 2);
		if (z > 2) close(z);
	}
	be_main();
}
