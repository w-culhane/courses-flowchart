.PHONY: all clean pdf svg

FONT := Iosevka Curly Slab
DOTARGS := -Gpad=0.5 -Nfontname="$(FONT)" -Efontname="$(FONT)" -Gfontname="$(FONT)"

SOURCES := $(wildcard courses_*.toml)

GVS := $(SOURCES:%.toml=%.gv)
PDFS := $(SOURCES:%.toml=%.pdf)
SVGS := $(SOURCES:%.toml=%.svg)

.SECONDARY: $(GVS)

all: pdf svg

pdf: $(PDFS)

svg: $(SVGS)

%.pdf: %.gv
	dot $< -Tpdf:cairo $(DOTARGS) -o $@

%.svg: %.gv
	dot $< -Tsvg:cairo $(DOTARGS) -o $@

%.gv: %.toml flowchart.py
	python3 flowchart.py $< > $@.tmp
	mv $@.tmp $@

clean:
	rm -f $(PDFS)
	rm -f $(SVGS)
	rm -f $(GVS)
