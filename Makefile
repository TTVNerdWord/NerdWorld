.PHONY: build test clean

build:
	python3 scripts/build_repo.py --output _site

test:
	python3 -m unittest discover -s tests -v

clean:
	rm -rf _site
