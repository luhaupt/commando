CXX = g++
CXXFLAGS = -std=c++17 -O2 -Wall -Wextra -Wpedantic

commando: src/main.cpp src/io.cpp src/algorithms.cpp src/commando.hpp
	$(CXX) $(CXXFLAGS) src/main.cpp src/io.cpp src/algorithms.cpp -o commando

.PHONY: clean
clean:
	rm -f commando
