#!/usr/bin/env python

# -*- coding: utf-8; -*-

#
# ./flag/etc/plan.py --horizon 8e12 --normalize --budget --format , \
#   baby/prelude/stable.txt | ( IFS= read -r head; echo ${head}; sort ) \
# > baby/prelude/stable.csv
#
# ./flag/etc/plan.py --horizon 2e12 --normalize --budget --format , \
#   baby/prelude/decay.txt | ( IFS= read -r head; echo ${head}; sort ) \
# > baby/prelude/decay.csv
#
from collections import Counter;
import argparse;
import glob;
import io;
import json;
import math;
from operator import itemgetter;
import os;
import re;
import sys;
import time;
import yaml;

def summarize_counts(path, argument):
  result = dict();
  for suffix in ["wds+register", "sample", "openeurollm", "source", "release"] if argument is None else [argument]:
    path = path.replace("/megatron-lm", "/counts");
    _ = os.path.join(path, suffix + ".json");
    if os.path.isfile(_):
      with open(_, encoding = "utf-8") as _:
        result[suffix] = json.load(_);
  return result;

def summarize_tags(metadata, dataset, part):
  def setify(dictionary, key):
    if dictionary is None or key not in dictionary: return set();
    _ = dictionary[key];
    if isinstance(_, list): return set(_);
    else: return {_};
  tags = setify(metadata, "tags");
  if "release" in metadata and part in metadata["release"]:
    tags |= setify(metadata["release"][part], "tags");
  return tags;

def main():

  start = time.time();

  parser = argparse.ArgumentParser(description = "Maintenance of OpenEuroLLM Training Data Collection");
  parser.add_argument("--horizon", type = lambda _: int(float(_)), default = 15e12);
  parser.add_argument("--normalize", action = "store_true", default = False);
  parser.add_argument("--pattern", type = str, default = None);
  parser.add_argument("--counts", type = str, default = None);
  parser.add_argument("--format", type = str, default = "plain");
  parser.add_argument("--test", action = "store_true", default = False);
  parser.add_argument("--sum", action = "store_true", default = False);
  parser.add_argument("--ratios", action = "store_true", default = False);
  parser.add_argument("--budget", action = "store_true", default = False);
  parser.add_argument("--sample", action = "store_true", default = False);
  parser.add_argument("--finepdfs", action = "store_true", default = False);
  parser.add_argument("--quiet", action = "store_true", default = False);
  parser.add_argument("inputs", nargs = "*");
  arguments = parser.parse_args();

  if arguments.counts is not None and arguments.counts.endswith(".json"):
    arguments.counts = arguments.counts[:-len(".json")];

  if arguments.sum:
    result = {"files": 0, "bytes": 0,
              "documents": 0, "segments": 0, "tokens": 0, "characters": 0,
              "time": 0, "errors": 0};
    required = Counter(); optional = set();
    for file in arguments.inputs:
      with open(file) as _:
        counts = json.load(_);
        for _ in ("files", "bytes", "documents", "segments",
                  "tokens", "characters", "time", "errors"):
          result[_] += counts[_];
        if "keys" in counts:
          required.update(counts["keys"]["required"]);
          optional.update(counts["keys"]["optional"]);
          
    n = len(arguments.inputs);
    for key, i in required.items():
      if i < n: optional.add(key);
    result["keys"] = {"required": [_ for _ in required.keys() if not _ in optional],
                      "optional": list(optional)};
    json.dump(result, sys.stdout, indent = 2);
    sys.exit(0);

  mix = dict();
  if arguments.test or arguments.budget or arguments.finepdfs or arguments.sample:
    pattern = re.compile(r"(0\.[0-9]+)[ \t](.+)$")
    filter = None;
    if arguments.pattern is not None:
      filter = re.compile(arguments.pattern);
    if arguments.sample:
      arguments.budget = True;
      arguments.format = "sample";
    
    with open(arguments.inputs[0], encoding = "utf-8") as stream:
      suffix = re.compile(r"/(:?shard)?[0-9_]+_text_document$");
      for i, line in enumerate(stream):
        line = line.strip();
        if line.startswith("#"): continue;
        _ = pattern.match(line)
        if _ is None:
          if not arguments.quiet:
            print("plan.py(): ignoring line #{}: {}."
                  "".format(i, line),
                  file = sys.stderr, flush = True);
          continue;

        ratio, path = _.groups();
        ratio = float(ratio);
        if ratio == 0:
          if not arguments.quiet:
            print("plan.py(): ignoring line #{}: {}."
                  "".format(i, line),
                  file = sys.stderr, flush = True);
          continue;

        _ = suffix.search(path);
        if _ is not None: path = path[:_.start()];
        if path in mix:
          mix[path]["ratio"] += ratio;
        else:
          dataset = re.sub(r"/megatron-lm.*", "", path);
          part = re.sub(r".+/megatron-lm/?", "", path);
          metadata = os.path.join(dataset, "metadata.yaml");
          language = "none";
          if not os.path.isfile(metadata):
            if not arguments.quiet:
              print("plan.py(): no metadata for {}/{}."
                    "".format(dataset, part), file = sys.stderr);
            sys.exit(1);
          else:
            with open(metadata, encoding = "utf-8") as _:
              metadata = yaml.safe_load(_);
              language = metadata.get("language", None);
              if language is None:
                if "release" in metadata and part in metadata["release"]:
                  language = metadata["release"][part].get("language", None);
              elif language.startswith("~"):
                _ = re.search(language[1:], part);
                if _ is not None and len(_.groups()) >= 1:
                  language = _.group(1);
          if language in {"est_Latn", "ekk_Latn"}: language = "ekk_Latn";
          elif language in {"lav_Latn", "lvs_Latn"}: language = "lvs_Latn";
          elif language in {"sqi_Latn", "als_Latn"}: language = "als_Latn";
          elif language in {"nor_Latn", "nob_Latn"}: language = "nob_Latn";
          if language is None or language == "":
            language = "none";
            if not arguments.quiet:
              print("plan.py(): no language for {}/{}."
                      "".format(dataset, part), file = sys.stderr);

          counts = summarize_counts(path, arguments.counts);
          active = True if filter is None or filter.search(path) else False;
          tags = summarize_tags(metadata, dataset, part);
          if not arguments.quiet and not "name" in metadata:
            print("plan.py(): no name for {}/{}."
                  "".format(dataset, part), file = sys.stderr);
            
          name = metadata.get("name", "");
          mix[path] = {"dataset": dataset, "part": part, "language": language,
                       "tags": tags, "name": name, "ratio": ratio, "active": active,
                       "counts": counts};
    sets = dict();
    for _ in mix.values():
      if not _["active"]: continue
      counts = _["counts"];
#      source = Counter(counts["openeurollm"] if "openeurollm" in counts else counts["source"]);
#      source.pop("keys");
      release = Counter(counts["release"]);
      release.pop("keys");
      language = _["language"].replace("-eng_Latn", "");
      language = language.replace("eng_Latn-", "");
      name = _["name"];
      if name not in sets:
        sets[name] = {"dataset": _["dataset"],
                      "parts": 1, "languages": {language}, "tags": _["tags"],
#                      "source": source,
                      "release": release, "ratio": _["ratio"]};
      else:
        sets[name]["parts"] += 1;
        sets[name]["languages"].add(language);
        sets[name]["tags"] |= _["tags"];
#        sets[name]["source"].update(source);
        sets[name]["release"].update(release);
        sets[name]["ratio"] += _["ratio"];
              
  if arguments.normalize:
    total = sum(_["ratio"] for _ in mix.values());
    if total != 1:
      for entry in mix.values():
        entry["ratio"] = entry["ratio"] / total;
  
  if arguments.test:
    datasets = set();
    for path, data in mix.items():
      if data["active"]: datasets.add(path.split("/")[0]);
    if not arguments.quiet:
      print("plan.py(): {} part(s) in {} dataset(s)."
            "".format(len([_ for _ in mix.values() if _["active"]]),
                      len(datasets)), file = sys.stderr);
    for dataset in datasets:
      metadata = os.path.join(dataset, "metadata.yaml");
      if not os.path.isfile(metadata):
        print("plan.py(): no metadata for {}."
              "".format(dataset), file = sys.stderr);
        continue;
      with open(metadata, encoding = "utf-8") as _:
        metadata = yaml.safe_load(_);
      if "release" not in metadata:
        print("plan.py(): no .release. block in metadata for {}."
              "".format(dataset), file = sys.stderr);
        continue;
      flat = False;
      for part, data in metadata["release"].items():
        if part in {"default"}:
          if "pack" in data and data["pack"] == "flat": flat = True;
          continue;
        if flat and (data is None or "pack" not in data or data["pack"] == "flat"):
          release = os.path.join(dataset, "release");
          counts = os.path.join(dataset, "counts", "release.json");
          tokens = os.path.join(dataset, "megatron-lm");
          checksums = os.path.join(dataset, "md5", "megatron-lm.md5");
        else:
          release = os.path.join(dataset, "release", part);
          counts = os.path.join(dataset, "counts", part, "release.json");
          tokens = os.path.join(dataset, "megatron-lm", part);
          checksums = os.path.join(dataset, "md5", part, "megatron-lm.md5");
        if not os.path.isdir(release):
          print("plan.py(): no .release. directory for {}."
                "".format(dataset + "/" + part), file = sys.stderr);
        else:
          if not os.path.isfile(counts):
            print("plan.py(): no .release. counts for {}."
                  "".format(dataset + "/" + part), file = sys.stderr);
          elif os.path.getmtime(release) > os.path.getmtime(counts):
            print("plan.py(): out-of-date .release. counts for {}."
                  "".format(dataset + "/" + part), file = sys.stderr);
          if not os.path.isdir(tokens):
            print("plan.py(): no .megatron-lm. directory for {}."
                  "".format(dataset + "/" + part), file = sys.stderr);
          elif not os.path.isfile(checksums):
            print("plan.py(): no .megatron-lm. checksums for {}."
                  "".format(dataset + "/" + part), file = sys.stderr);
          elif os.path.getmtime(tokens) > os.path.getmtime(checksums):
            print("plan.py(): out-of-date .megatron-lm. checksums for {}."
                  "".format(dataset + "/" + part), file = sys.stderr);
          else:
            i = len(glob.glob(os.path.join(tokens, "*.info.json")));
            i += len(glob.glob(os.path.join(tokens, "*_text_document.bin")));
            i += len(glob.glob(os.path.join(tokens, "*_text_document.idx")));
            with open(checksums, "rb") as stream:
              j = sum(1 for _ in stream);
            if i != j:
              print("plan.py(): mismatch ({} vs. {}) in .megatron-lm. checksums for {}."
                    "".format(i, j, dataset + "/" + part), file = sys.stderr);
              
  if arguments.budget:
    languages = dict(); totals = {"s": 0, "r": 0, "b": 0};
    if arguments.format == ",":
      print("dataset,part,language,tags,budget,usage"
            ",source tokens,source documents,source length"
            ",sample tokens,sample documents,sample length"
            ",token reduction,document reduction",
            ",release tokens,release documents,release length"
            ",token reduction,document reduction");
    elif arguments.format == "md":
      print("| **Dataset** | **Part** | **Source Tokens** | **Release Tokens** | **%**| **Token Budget** | **%** | **Share** |\n"
            "|-------------|----------|------------------:|-------------------:|-----:|-----------------:|------:|----------:|");
    for path, data in sorted(mix.items(), key = itemgetter(0)):
      if not data["active"]: continue;
      counts = data["counts"];
      if ("source" not in counts and "openeurollm" not in counts
          and (arguments.counts is None or arguments.counts not in counts)):
        if not arguments.quiet:
          print("plan.py(): no .source. counts for {}:{} (#{})."
                "".format(data["dataset"], data["part"], i),
                file = sys.stderr, flush = True);
        continue;
      if arguments.counts is not None:
        source = counts[arguments.counts];
      else:
        source = counts["openeurollm"] if "openeurollm" in counts else counts["source"];
      sample = None;
      for _ in {"wds+register", "sample"}:
        if _ in counts: sample = counts[_];
      if "release" in counts: release = counts["release"];
      else: release = None;
      tokens = source["tokens"] if sample is None else sample["tokens"];
      documents = source["documents"] if sample is None else sample["documents"];
      budget = math.ceil(arguments.horizon * data["ratio"] / 1e6);
      pool = math.floor(tokens / 1e6);
      percent = budget / pool * 100;
      if arguments.format == "plain":
         print("{}:{}: {:,}m tokens of {:,}m ({:,.1f}%)."
               "".format(data["dataset"], data["part"], budget, pool, percent));
      elif arguments.format == "yaml":
        print("  {}:".format(data["part"]));
        #
        # per suggestion by @spyysalo, aim for shards around 100b tokens
        #
        shard = 1e11 / (tokens / documents);
        if shard > 1e6: shard = "{}md".format(round(shard / 1e6));
        elif shard > 1e3: shard = "{}kd".format(round(shard / 1e3));
        else: shard = "{}d".format(round(shard));
        percent = math.ceil(percent);
        if percent >= 100:
          print(f"    sample: full\n    shard: {shard}");
        else:
          print("    sample: random\n    budget: {}%\n    shard: {}"
                "".format(percent, shard));
      elif arguments.format == "sample":
        if sample is None: continue;
        print("{}:{}: {:,}m source tokens |{:,.1f}|; "
              "{:,}m sample tokens |{:,.1f}| "
              "({:,.1f}%)."
              "".format(data["dataset"], data["part"],
                        source["tokens"] // 1e6,
                        source["tokens"] / source["documents"],
                        sample["tokens"] // 1e6,
                        sample["tokens"] / sample["documents"],
                        sample["tokens"] / source["tokens"] * 100));
      elif arguments.format == ",":
        budget = math.ceil(arguments.horizon * data["ratio"]);
        print("{},{},{},{},{},{:.3f}"
              ",{},{},{:.1f}"
              "".format(data["dataset"], data["part"], data["language"],
                        " ".join(data["tags"]),
                        budget, budget / tokens,
                        source["tokens"], source["documents"],
                        source["tokens"] / source["documents"]),
              end = "");
        if sample is None:
          print(",,,,,", end = "");
        else:
          print(",{},{},{:.1f}"
                ",{:.3f},{:.3f}"
                "".format(sample["tokens"], sample["documents"],
                          sample["tokens"] / sample["documents"],
                          sample["tokens"] / source["tokens"],
                          sample["documents"] / source["documents"]),
                end = "");
        if release is None or release["tokens"] == 0 or release["documents"] == 0:
          print(",,,,,");
        else:
          print(",{},{},{:.1f}"
                ",{:.3f},{:.3f}"
                "".format(release["tokens"], release["documents"],
                          release["tokens"] / release["documents"],
                          release["tokens"] / source["tokens"],
                          release["documents"] / source["documents"]));
      elif arguments.format == "md":
        #
        # Markdown table with summary statistics
        #
        s = source["tokens"];
        r = release["tokens"];
        b = math.ceil(arguments.horizon * data["ratio"]);
        part = data["part"];
        if part != "": part = "`" + part + "`";
        print("| `{}` | {} | {:,} | {:,} | {:.1f} | {:,} | {:.1f} | {:.2f} |"
              "".format(data["dataset"], part,
                        s, r, r / s * 100, b, b / r * 100,
                        b / arguments.horizon * 100));
        totals["s"] += s;
        totals["r"] += r;
        totals["b"] += b;
        l = data["language"];
        if l in {None, ""}: l = "none";
        if l in languages:
          languages[l]["s"] += s;
          languages[l]["r"] += r;
          languages[l]["b"] += b;
        else:
          languages[l] = {"l": l, "s": s, "r": r, "b": b};

    if arguments.format == "md":
      s = totals["s"]; r = totals["r"]; b = totals["b"];
      print("| **Total** | | {:,} | {:,} | {:.1f} | {:,} | {:.1f} | {:.2f} |\n"
            "".format(s, r, r / s * 100, b, b / r * 100,
                      b / arguments.horizon * 100));
      
      print("| **Language** | **Source Tokens** | **Release Tokens** | **%**| **Token Budget** | **%** | **Share** |\n"
            "|--------------|------------------:|-------------------:|-----:|-----------------:|------:|----------:|");
      n = sum(_["b"] for _ in languages.values());
      for _ in sorted(languages.values(), key = itemgetter("b"), reverse = True):
        print("| `{}` | {:,} | {:,} | {:.1f} | {:,} | {:.1f} | {:.1f} |"
              "".format(_["l"], _["s"], _["r"],
                        _["r"] / _["s"] * 100,
                        _["b"], _["b"] / _["r"] * 100,
                        _["b"] / n * 100));
      
      s = sum(_["s"] for _ in languages.values());
      r = sum(_["r"] for _ in languages.values());
      b = sum(_["b"] for _ in languages.values());
      print("| **Total** | **{:,}** | **{:,}** | **{:.1f}** | **{:,}** | **{:.1f}** | **{:.1f}** |"
            "".format(s, r, r / s * 100, b, b / r * 100, b / n * 100));
    elif arguments.format == "tex":
      total = {"parts": 0, "languages": set(), "tokens": 0};
      unique = {"parts": 0, "languages": set(), "tokens": 0};
      for name, _ in sorted(sets.items(),
                            key = lambda _: _[1]["ratio"] if arguments.ratios else _[0],
                            reverse = arguments.ratios):
        if "none" in _["languages"]: _["languages"].remove("none");
        total["parts"] += _["parts"];
        total["languages"] |= _["languages"];
        total["tokens"] += _["release"]["tokens"];
        dataset = _["dataset"];
        if not "-nuggets" in dataset and not "-pure" in dataset and not "-bsc-edu" in dataset:
          unique["parts"] += _["parts"];
          unique["languages"] |= _["languages"];
          unique["tokens"] += _["release"]["tokens"];
#        print("  {} & {} & {} & {} & {:,}B & {:,.1f}\\%\\\\"
        print("  {} & {} & {} & {} & {:,}B\\\\"
              "".format(name, _["parts"], len(_["languages"]),
                        ", ".join(sorted(_["tags"])),
#                        _["source"]["tokens"],
                        round(_["release"]["tokens"] / 1e9)));
      print("  \\midrule\n  {} & {} & {} &  & {:,}B\\\\"
            "".format("\\textbf{Total}",
                      total["parts"], len(total["languages"]),
                      round(total["tokens"] / 1e9)));
      if unique["tokens"] != total["tokens"]:
        print("  {} & {} & {} &  & {:,}B\\\\"
              "".format("\\textbf{Original}",
                        unique["parts"], len(unique["languages"]),
                        round(unique["tokens"] / 1e9)));
      print(sorted(total["languages"]), file = sys.stderr);
#      print(sum(_["ratio"] for _ in sets.values()));

    sys.exit(0);

  if arguments.finepdfs:
    for path, data in mix.items():
      if path.startswith("finepdfs-1.0.0"):
        edu = path.replace("finepdfs-1.0.0", "finepdfs-edu-1.0.0");
        if edu not in mix:
          print("{:,.6f} {}".format(data["ratio"], path));
          continue;
        n = data["ratio"] + mix[edu];
        _ = os.path.join(edu.replace("/megatron-lm", "/counts"), arguments.counts)
        with open(_, encoding = "utf-8") as _:
          r = min(n, json.load(_)["tokens"] / arguments.horizon);
          print("{:,.6f} {}".format(r, edu));
          if n > r: print("{:,.6f} {}".format(n - r, path));
    sys.exit(0);
    

if __name__ == "__main__":
  main();
