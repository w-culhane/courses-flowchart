.PHONY: all clean pdf svg json test check-layout tune

# Fail a recipe when any command in its pipe fails, not just the last.
SHELL := bash
.SHELLFLAGS := -o pipefail -c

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
BANDS := $(NAMES:%=$(BUILD_DIR)/%.bands)
JSON_GVS := $(NAMES:%=$(BUILD_DIR)/%.json.gv)
PDFS := $(NAMES:%=$(BUILD_DIR)/%.pdf)
SVGS := $(NAMES:%=$(BUILD_DIR)/%.svg)
JSONS := $(NAMES:%=$(BUILD_DIR)/%.json)

JSON_PYARGS := --compact --char-aspect 0.60 --cell-padding 4 --max-title-width 21 --ranksep 0.45 --nodesep 0.28 --no-legend

.SECONDARY: $(GVS) $(BANDS) $(JSON_GVS)

all: pdf svg json

pdf: $(PDFS)

svg: $(SVGS)

json: $(JSONS)

check-layout: $(NAMES:%=check-layout-%) $(NAMES:%=check-layout-json-%)

check-layout-json-%: $(BUILD_DIR)/%.json.gv
	dot $< -Tjson $(JSON_DOTARGS) | $(FLOWCHART) --layout $(LAYOUT_DIR)/$*.toml --check $(DATA_DIR)/$*.toml

check-layout-%: $(BUILD_DIR)/%.gv
	dot $< -Tjson $(DOTARGS) | $(FLOWCHART) --layout $(LAYOUT_DIR)/$*.toml --check $(DATA_DIR)/$*.toml

# Search for a better course order, e.g. make tune NAME=courses_grad SECONDS=120
NAME := courses_undergrad
SECONDS := 60
tune:
	$(PYTHON) -m flowchart.tune $(DATA_DIR)/$(NAME).toml $(LAYOUT_DIR)/$(NAME).toml \
		--seconds $(SECONDS) --variant "$(FONT)" "" --variant "$(JSON_FONT)" "$(JSON_PYARGS)"

test:
	$(PYTHON) -m unittest discover -s tests -v

$(BUILD_DIR):
	mkdir -p $@

# Bands need the finished layout, so lay out once to place them and again to draw.
$(BUILD_DIR)/%.bands: $(BUILD_DIR)/%.gv
	dot $< -Tjson $(DOTARGS) | $(FLOWCHART) --layout $(LAYOUT_DIR)/$*.toml --bands $(DATA_DIR)/$*.toml > $@.tmp
	mv $@.tmp $@

$(BUILD_DIR)/%.pdf: $(BUILD_DIR)/%.gv $(BUILD_DIR)/%.bands
	dot $< -Tpdf:cairo $(DOTARGS) -G_background="$$(cat $(word 2,$^))" -o $@

$(BUILD_DIR)/%.svg: $(BUILD_DIR)/%.gv $(BUILD_DIR)/%.bands $(PY_SOURCES) | $(BUILD_DIR)
	dot $< -Tsvg:cairo $(DOTARGS) -G_background="$$(cat $(word 2,$^))" | $(FLOWCHART) --style-svg --layout $(LAYOUT_DIR)/$*.toml $(DATA_DIR)/$*.toml > $@.tmp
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
