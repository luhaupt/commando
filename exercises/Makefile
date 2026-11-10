CXX      ?= g++
CXXFLAGS ?= -std=c++17 -O3 -Wall -Wextra -Wpedantic
LDFLAGS  ?=

# Optional: make NATIVE=1 -> adds -march=native
ifeq ($(NATIVE),1)
CXXFLAGS += -march=native
endif

# Root folder that contains the task subfolders (1.4, 1.5, ...).
# If the Makefile sits next to exercises/, that folder is used;
# if it sits directly inside exercises/, "." is used.
# Can be overridden: make ROOT=some/path
ROOT ?= $(if $(wildcard exercises),exercises,.)

# All subfolders that contain at least one .cpp file
DIRS  := $(sort $(patsubst %/,%,$(dir $(wildcard $(ROOT)/*/*.cpp))))
NAMES := $(notdir $(DIRS))

# Arguments passed to the program by "make run-<name>", e.g.
#   make run-1.4 ARGS="--n 22 --elem 64 --M 1048576 --B 64"
ARGS ?=

# Template instantiated once per task folder.
#   $(1) = path of the folder, $(2) = folder name (= target name)
# Dollar signs that must survive the eval are doubled ($$).
define TASK_template
# Object files of this folder
$(2)_OBJS := $$(patsubst %.cpp,%.o,$$(wildcard $(1)/*.cpp))

# Link all objects of this folder into one executable called "prog"
$(1)/prog: $$($(2)_OBJS)
	$$(CXX) $$^ -o $$@ $$(LDFLAGS)

.PHONY: $(2) run-$(2) clean-$(2)

# "make 1.4" builds the executable of that folder
$(2): $(1)/prog

# "make run-1.4" builds and runs it from inside the folder
run-$(2): $(2)
	cd $(1) && ./prog $$(ARGS)

# "make clean-1.4" removes build artifacts of that folder only
clean-$(2):
	rm -f $(1)/*.o $(1)/*.d $(1)/prog
endef

# Generate the targets above for every detected folder
$(foreach d,$(DIRS),$(eval $(call TASK_template,$(d),$(notdir $(d)))))

.PHONY: all run clean list

# Aggregate targets over all task folders
all: $(NAMES)

run: $(addprefix run-,$(NAMES))

clean: $(addprefix clean-,$(NAMES))

# Show which task folders were detected
list:
	@echo "Detected tasks: $(NAMES)"

# Generic compile rule; -MMD -MP writes .d files so that header
# changes trigger a rebuild of the dependent objects
%.o: %.cpp
	$(CXX) $(CXXFLAGS) -MMD -MP -c $< -o $@

-include $(wildcard $(ROOT)/*/*.d)
