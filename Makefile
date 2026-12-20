.PHONY: all clean pdf svg

FONT := Iosevka Curly Slab
INKARGS := --batch-process --export-area-page
DOTARGS := -Tsvg:cairo -Gpad=0.5 -Nfontname="$(FONT)" -Efontname="$(FONT)"

SOURCES := $(wildcard courses_*.toml)

GVS := $(SOURCES:%.toml=%.gv)
PDFS := $(SOURCES:%.toml=%.pdf)
SVGS := $(SOURCES:%.toml=%.svg)

.SECONDARY: $(GVS)

all: pdf svg

pdf: $(PDFS)

svg: $(SVGS)

%.pdf: %.svg
	inkscape $^ $(INKARGS) -o $@

%.svg: %.gv
	dot $^ $(DOTARGS) -o $@

%.gv: %.toml flowchart.py
	python3 flowchart.py $< > $@.tmp
	mv $@.tmp $@

clean:
	rm -f $(PDFS)
	rm -f $(SVGS)
	rm -f $(GVS)
