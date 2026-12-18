import logging
import json
import hydra
import re
from pathlib import Path
import pandas as pd
import yaml


LOGGER = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

ICD_OUTPUT_DIR = Path("conf/outcomes")


def read_codes(excel_path, code_column):
    # Read the master ICD table and return the column of valid code strings.
    df = pd.read_excel(excel_path, dtype=str)
    if code_column not in df.columns:
        raise ValueError(f"{excel_path} columns: {list(df.columns)}")
    return df[code_column].dropna().str.strip().tolist()

def expand_prefix(spec):
    # Turn one prefix/range spec into concrete prefixes, e.g. I + 00..99.
    if isinstance(spec, (int, str)):
        return [str(spec)]

    start, end = spec["range"]
    prefix = str(spec.get("prefix", ""))
    zfill = spec.get("zfill")
    return [
        f"{prefix}{str(value).zfill(int(zfill)) if zfill else value}"
        for value in range(int(start), int(end) + 1)
    ]

def matching_codes(codes, prefix_specs):
    # Keep every master code whose text starts with one of the requested prefixes.
    prefixes = [
        prefix
        for spec in prefix_specs or []
        for prefix in expand_prefix(spec)
        if prefix
    ]
    if not prefixes:
        return []

    pattern = re.compile(r"^(?:" + "|".join(re.escape(prefix) for prefix in prefixes) + r")")
    matched = [code for code in codes if pattern.match(code)]
    return sorted(set(matched))

def numbered_blocks(section, prefix):
    # Find numbered YAML blocks like icdset1, icdset2 and return them in order.
    blocks = []
    normalized_prefix = prefix.replace("_", "")
    for key, value in section.items():
        normalized_key = key.replace("_", "")
        if not normalized_key.startswith(normalized_prefix):
            continue

        suffix = normalized_key.removeprefix(normalized_prefix)
        order = int(suffix) if suffix.isdigit() else 0
        block = dict(value)
        blocks.append((order, key, block))
    return [(key, block) for _, key, block in sorted(blocks)]

def codes_for_set(master_codes, code_set, version):
    # Combine any exact codes with codes matched from prefix/range specs.
    exact = [str(code) for code in code_set.get(version, [])]
    matched = matching_codes(master_codes, code_set.get(f"{version}_prefixes", []))
    return exact + matched


def format_codes(codes):
    return "[" + ", ".join(json.dumps(code) for code in codes) + "]"


def icdset_lines(key, code_set, icd9_codes, icd10_codes):
    return [
        f"  {key}:",
        f"    icd9: {format_codes(codes_for_set(icd9_codes, code_set, 'icd9'))}",
        f"    icd10: {format_codes(codes_for_set(icd10_codes, code_set, 'icd10'))}",
    ]


def existing_icdsets(path):
    # Existing YAMLs are hand-maintained after creation, so only detect ICD sets.
    if not path.exists():
        return set()
    with path.open("r") as file:
        outcome = next(iter((yaml.safe_load(file) or {}).values()), {})
    return {
        key
        for key, value in outcome.items()
        if key.replace("_", "").startswith("icdset") and isinstance(value, dict)
    }


def write_outcome(outcome, spec, icd9_codes, icd10_codes):
    # Create a new outcome YAML, or append only missing icdset* blocks.
    path = ICD_OUTPUT_DIR / f"{outcome}.yaml"
    new_lines = []

    for key, code_set in numbered_blocks(spec, "icdset"):
        if key not in existing_icdsets(path):
            new_lines.extend(icdset_lines(key, code_set, icd9_codes, icd10_codes))

    if path.exists():
        if new_lines:
            with path.open("a", encoding="utf-8") as file:
                file.write("\n" + "\n".join(new_lines) + "\n")
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    header = [
        f"{outcome}:",
        f"  short_name: {json.dumps(spec.get('short_name', outcome))}",
        f"  long_name: {json.dumps(spec.get('long_name', outcome))}",
    ]
    path.write_text("\n".join(header + new_lines) + "\n", encoding="utf-8")

def run(cfg):
    # conf/icd_spec.yaml is the short request file; conf/icd_codes/*.yaml is the registry.
    with open(cfg.icdspec, "r") as file:
        icd_spec = yaml.safe_load(file) or {}

    icd9_codes = read_codes(cfg.icd9_excel, cfg.get("icd9_code_column", "CODE"))
    icd10_codes = read_codes(cfg.icd10_excel, cfg.get("icd10_code_column", "CODE"))

    for outcome, spec in icd_spec.items():
        write_outcome(outcome, spec, icd9_codes, icd10_codes)


@hydra.main(config_path="../conf", config_name="config", version_base=None)
def main(cfg):
    run(cfg)


if __name__ == "__main__":
    main()
