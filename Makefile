.PHONY: all clean pdf svg

FONT := Iosevka Curly Slab
INKARGS := --batch-process --export-area-page
DOTARGS := -Tsvg:cairo -Gpad=0.5 -Nfontname="$(FONT)" -Efontname="$(FONT)"

SOURCES := $(wildcard *.gv)

PDFS := $(SOURCES:%.gv=%.pdf)
SVGS := $(SOURCES:%.gv=%.svg)

all: pdf svg

pdf: $(PDFS)

svg: $(SVGS)

%.pdf: %.svg
	inkscape $^ $(INKARGS) -o $@

%.svg: %.gv
	dot $^ $(DOTARGS) -o $@

clean:
	rm -f $(PDFS)
	rm -f $(SVGS)
