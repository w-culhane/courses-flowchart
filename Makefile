.PHONY: all clean pdf svg json test

FONT := Iosevka Curly Slab
JSON_FONT := Liberation Mono
DOTARGS := -Gpad=0.5 -Nfontname="$(FONT)" -Efontname="$(FONT)" -Gfontname="$(FONT)"
JSON_DOTARGS := -Gpad=0 -Nfontname="$(JSON_FONT)" -Efontname="$(JSON_FONT)" -Gfontname="$(JSON_FONT)"

DATA_DIR := data
LAYOUT_DIR := layout
BUILD_DIR := build
SRC_DIR := src

PYTHON := PYTHONPATH=$(SRC_DIR) python3
FLOWCHART := $(PYTHON) -m flowchart

PY_SOURCES := $(wildcard $(SRC_DIR)/flowchart/*.py)
SOURCES := $(wildcard $(DATA_DIR)/courses_*.toml)
NAMES := $(patsubst $(DATA_DIR)/%.toml,%,$(SOURCES))

GVS := $(NAMES:%=$(BUILD_DIR)/%.gv)
JSON_GVS := $(NAMES:%=$(BUILD_DIR)/%.json.gv)
PDFS := $(NAMES:%=$(BUILD_DIR)/%.pdf)
SVGS := $(NAMES:%=$(BUILD_DIR)/%.svg)
JSONS := $(NAMES:%=$(BUILD_DIR)/%.json)

JSON_PYARGS := --compact --char-aspect 0.60 --cell-padding 4 --max-title-width 21 --ranksep 0.45 --nodesep 0.28 --no-legend

.SECONDARY: $(GVS) $(JSON_GVS)

all: pdf svg json

pdf: $(PDFS)

svg: $(SVGS)

json: $(JSONS)

test:
	$(PYTHON) -m unittest discover -s tests -v

$(BUILD_DIR):
	mkdir -p $@

$(BUILD_DIR)/%.pdf: $(BUILD_DIR)/%.gv | $(BUILD_DIR)
	dot $< -Tpdf:cairo $(DOTARGS) -o $@

$(BUILD_DIR)/%.svg: $(BUILD_DIR)/%.gv $(PY_SOURCES) | $(BUILD_DIR)
	dot $< -Tsvg:cairo $(DOTARGS) | $(FLOWCHART) --style-svg > $@.tmp
	mv $@.tmp $@

$(BUILD_DIR)/%.json: $(BUILD_DIR)/%.json.gv $(DATA_DIR)/%.toml $(LAYOUT_DIR)/%.toml $(PY_SOURCES) | $(BUILD_DIR)
	dot $< -Tjson $(JSON_DOTARGS) | $(FLOWCHART) $(JSON_PYARGS) --layout $(LAYOUT_DIR)/$*.toml --to-json $(DATA_DIR)/$*.toml > $@.tmp
	mv $@.tmp $@

$(BUILD_DIR)/%.gv: $(DATA_DIR)/%.toml $(LAYOUT_DIR)/%.toml $(PY_SOURCES) | $(BUILD_DIR)
	$(FLOWCHART) --layout $(LAYOUT_DIR)/$*.toml $< > $@.tmp
	mv $@.tmp $@

$(BUILD_DIR)/%.json.gv: $(DATA_DIR)/%.toml $(LAYOUT_DIR)/%.toml $(PY_SOURCES) | $(BUILD_DIR)
	$(FLOWCHART) $(JSON_PYARGS) --layout $(LAYOUT_DIR)/$*.toml $< > $@.tmp
	mv $@.tmp $@

clean:
	rm -rf $(BUILD_DIR)
