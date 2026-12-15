dclm-1.0/counts/source.json: dclm-1.0/counts/*/*/source.json
	./etc/plan.py --sum $^ > $@;

starcoder-0.0.0/counts/source.json: starcoder-0.0.0/counts/*/source.json
	./etc/plan.py --sum $^ > $@;

dclm-1.0/counts/release.json: dclm-1.0/counts/*/*/release.json
	./etc/plan.py --sum $^ > $@;

starcoder-0.0.0/counts/release.json: starcoder-0.0.0/counts/*/release.json
	./etc/plan.py --sum $^ > $@;

clean:
	find . -name .\*.counts.json | xargs rm;
	find . -name .\*.md5 | xargs rm;

prelude/stable.csv: prelude/stable.txt ../flag/etc/plan.py
	( \
	  cd ..; \
	  ./flag/etc/plan.py --horizon 8e12 --normalize --budget --format , \
	    baby/prelude/stable.txt | ( IFS= read -r head; echo $${head}; sort ) \
	) > $@;

prelude/decay.csv: prelude/decay.txt ../flag/etc/plan.py
	( \
	  cd ..; \
	  ./flag/etc/plan.py --horizon 2e12 --normalize --budget --format , \
	    baby/prelude/decay.txt | ( IFS= read -r head; echo $${head}; sort ) \
	) > $@;

