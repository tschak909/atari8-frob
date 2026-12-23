all: frobtest.bin
frobtest.bin: frobtest.s frobtest.cfg
	ca65 -o frobtest.o frobtest.s
	ld65 -C frobtest.cfg -o $@ -Ln frobtest.lbl frobtest.o
clean:
	rm -f frobtest.o frobtest.bin frobtest.lbl
