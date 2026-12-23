# The 800 self-test: selftest.xex (an Atari DOS binary, runs at $4000).
all: selftest.xex
selftest.xex: selftest.s selftest.cfg ../../debugger/frob.inc ../vcs/frobtest.bin mkxex.py
	ca65 -o selftest.o selftest.s
	ld65 -C selftest.cfg -o selftest.bin selftest.o
	python3 -I mkxex.py selftest.bin 0x4000 $@
../vcs/frobtest.bin:
	$(MAKE) -C ../vcs
clean:
	rm -f selftest.o selftest.bin selftest.xex
