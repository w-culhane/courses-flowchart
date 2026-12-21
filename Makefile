.PHONY: all clean pdf svg json

FONT := Iosevka Curly Slab
JSON_FONT := Liberation Mono
DOTARGS := -Gpad=0.5 -Nfontname="$(FONT)" -Efontname="$(FONT)" -Gfontname="$(FONT)"
JSON_DOTARGS := -Gpad=0 -Nfontname="$(JSON_FONT)" -Efontname="$(JSON_FONT)" -Gfontname="$(JSON_FONT)"

SRC_DIR := src
PYTHON := PYTHONPATH=$(SRC_DIR) python3
FLOWCHART := $(PYTHON) -m flowchart
PY_SOURCES := $(wildcard $(SRC_DIR)/flowchart/*.py)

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

%.svg: %.gv $(PY_SOURCES)
	dot $< -Tsvg:cairo $(DOTARGS) | $(FLOWCHART) --style-svg > $@.tmp
	mv $@.tmp $@

JSON_PYARGS := --compact --char-aspect 0.60 --cell-padding 4 --max-title-width 21 --ranksep 0.30 --nodesep 0.25 --no-legend

%.json: %.json.gv %.toml $(PY_SOURCES)
	dot $< -Tjson $(JSON_DOTARGS) | $(FLOWCHART) $(JSON_PYARGS) --to-json $*.toml > $@.tmp
	mv $@.tmp $@

%.gv: %.toml $(PY_SOURCES)
	$(FLOWCHART) $< > $@.tmp
	mv $@.tmp $@

%.json.gv: %.toml $(PY_SOURCES)
	$(FLOWCHART) $(JSON_PYARGS) $< > $@.tmp
	mv $@.tmp $@

clean:
	rm -f $(PDFS)
	rm -f $(SVGS)
	rm -f $(JSONS)
	rm -f $(GVS)
	rm -f $(JSON_GVS)
