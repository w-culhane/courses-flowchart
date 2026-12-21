.PHONY: all clean pdf svg json

FONT := Iosevka Curly Slab
JSON_FONT := Liberation Mono
DOTARGS := -Gpad=0.5 -Nfontname="$(FONT)" -Efontname="$(FONT)" -Gfontname="$(FONT)"
JSON_DOTARGS := -Gpad=0 -Nfontname="$(JSON_FONT)" -Efontname="$(JSON_FONT)" -Gfontname="$(JSON_FONT)"

SOURCES := $(wildcard courses_*.toml)

GVS := $(SOURCES:%.toml=%.gv)
JSON_GVS := $(SOURCES:%.toml=%.json.gv)
PDFS := $(SOURCES:%.toml=%.pdf)
SVGS := $(SOURCES:%.toml=%.svg)
JSONS := $(SOURCES:%.toml=%.json)

.SECONDARY: $(GVS) $(JSON_GVS)

all: pdf svg json

pdf: $(PDFS)

svg: $(SVGS)

json: $(JSONS)

%.pdf: %.gv
	dot $< -Tpdf:cairo $(DOTARGS) -o $@

%.svg: %.gv flowchart.py
	dot $< -Tsvg:cairo $(DOTARGS) | python3 flowchart.py --style-svg > $@.tmp
	mv $@.tmp $@

%.json: %.json.gv %.toml flowchart.py
	dot $< -Tjson $(JSON_DOTARGS) | python3 flowchart.py --to-json $*.toml > $@.tmp
	mv $@.tmp $@

%.gv: %.toml flowchart.py
	python3 flowchart.py $< > $@.tmp
	mv $@.tmp $@

%.json.gv: %.toml flowchart.py
	python3 flowchart.py --char-aspect 0.64 --cell-padding 6 --no-legend $< > $@.tmp
	mv $@.tmp $@

clean:
	rm -f $(PDFS)
	rm -f $(SVGS)
	rm -f $(JSONS)
	rm -f $(GVS)
	rm -f $(JSON_GVS)
