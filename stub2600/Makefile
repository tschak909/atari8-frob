# frob 2600 monitor stub -> stub.bin + ../core/frob_stub.c
all: ../core/frob_stub.c

stub.bin stub.lbl: stub.s stub.cfg
	ca65 -o stub.o stub.s
	ld65 -C stub.cfg -o stub.bin -Ln stub.lbl stub.o

../core/frob_stub.c: stub.bin stub.lbl mksyms.py
	python3 -I mksyms.py stub.lbl stub.bin $@

clean:
	rm -f stub.o stub.bin stub.lbl
.PHONY: all clean
