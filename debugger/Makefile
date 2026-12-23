# frob 2600 debugger for the Atari 800 -> frobdbg.bin (the 8K at $8000-$9FFF)
SRC = common.s main.s
all: frobdbg.bin

tables.inc: gen_tables.py
	python3 -I gen_tables.py $@

%.o: %.s frob.inc tables.inc
	ca65 -o $@ $<

frobdbg.bin: common.o main.o frobdbg.cfg
	ld65 -C frobdbg.cfg -o $@ -m frobdbg.map -Ln frobdbg.lbl common.o main.o

clean:
	rm -f *.o frobdbg.bin frobdbg.map frobdbg.lbl
.PHONY: all clean
