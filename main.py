import argparse
import json
import sys
from dataclasses import replace
from io import TextIOWrapper
from pathlib import Path
from pprint import pprint

from analyzers.repository_analyzer import RULES, scan_repository
from analyzers.technology_detector import detect_technologies
from analyzers.workflow_analyzer import extract_direct_files, extract_executed_commands
from config.feature_flags import load_feature_flags
from context.missing_information import analyze_missing_information, combine_rankings, load_missing_config
from context.relationships import discover_dependencies
from context.relevance_scorer import calculate_relevance


ROOT = Path(__file__).resolve().parent


def analyze_job(repo_path, log, flags):
    """Un singur job, cu același inventar pentru A și B."""
    inventory = scan_repository(repo_path)
    files = {f["path"] for group in inventory.values() for f in group}
    commands = extract_executed_commands(log)
    result = {
        "technologies": detect_technologies(files, commands),
        "commands": commands, "direct": [], "a": {}, "b": None, "ab": {},
    }
    settings = RULES["execution_relevance"]
    if flags.execution_relevance:
        direct = extract_direct_files(commands, files)
        dependencies = discover_dependencies(direct, repo_path, files)
        result["direct"] = direct
        result["a"] = calculate_relevance(dependencies, settings, flags)
    if flags.missing_information:
        config = load_missing_config()
        report = analyze_missing_information(log, repo_path, commands, config, flags, inventory)
        result["b"] = report
        if flags.execution_relevance:
            maximum = 1 + (settings["bonus_weight"] if flags.use_multiple_origins_bonus else 0)
            # Dacă B nu are dovezi, păstrăm scorul normalizat A integral.
            share = config["execution_share"] if report["ranking"] else 1.0
            if not result["a"]:
                share = 0.0
            result["ab"] = combine_rankings(result["a"], report["ranking"], share, maximum)
    return result


def dependency_tree(result: dict) -> str:
    """Afișează drumurile minime BFS per origine și scorurile deja calculate în A."""
    ranking = result["a"]
    if not ranking:
        return "Nu am identificat fișiere directe."

    # Aceeași cale poate avea părinți diferiți în funcție de comandă și sursă.
    children = {}
    contributions = {}
    for path, info in ranking.items():
        for origin in info["origins"]:
            root = (origin["order"], origin["source"])
            children.setdefault((root, origin["parent"]), {})[path] = origin["distance"]
        for entry in info["contributions"]:
            root = (entry["order"], entry["source"])
            contributions[root, path] = entry["contribution"]

    lines = ["A3–A4 · Arbori de dependențe (drumuri minime BFS)",
             "d = distanță  |  contrib. = aportul comenzii  |  A = scor total cu bonus"]
    for command in result["commands"]:
        order = command["order"]
        roots = list(dict.fromkeys(d["path"] for d in result["direct"] if d["order"] == order))
        if not roots:
            continue
        lines.append(f"\n#{order} [{command['status']}] {command['command']}")
        stack = [(path, path, 0, "", i == len(roots) - 1)
                 for i, path in reversed(list(enumerate(roots)))]
        while stack:
            source, path, distance, prefix, last = stack.pop()
            root = (order, source)
            branch = "└── " if last else "├── "
            value = contributions.get((root, path))
            # Pentru două surse din aceeași comandă se punctează o singură cale.
            part = f"{value:.4f}" if value is not None else "deja inclusă"
            lines.append(f"{prefix}{branch}{path}  d={distance}  contrib.={part}  A={ranking[path]['score']:.4f}")
            indent = prefix + ("    " if last else "│   ")
            nodes = children.get((root, path), {})
            for i, (child, depth) in reversed(list(enumerate(nodes.items()))):
                stack.append((source, child, depth, indent, i == len(nodes) - 1))
    return "\n".join(lines)


def display(result, flags, verbose=True, tree=False):
    print("Ecosisteme:", ", ".join(result["technologies"]))
    if verbose and not tree:
        print("A1 - Comenzi și statusuri")
        pprint(result["commands"], sort_dicts=False)
    if flags.execution_relevance:
        if tree and result["a"]:
            print(dependency_tree(result))
            print("\nClasament A · scor total pe fișier")
        else:
            print("A2 - Referințe directe:", [f["path"] for f in result["direct"]])
            print("A3–A4 - Dependențe și scoruri de execuție")
        for path, info in result["a"].items():
            print(f"  {info['score']:.4f}  {path}  d={info['distance']}  "
                  f"origini={len(info['origins'])}  bonus={info['bonus']:.4f}")
        if not result["a"]:
            print("  Nu am identificat fișiere directe.")
    report = result["b"]
    if report and report["item"]:
        item = report["item"]
        print("B1 - Resursă raportată:", item["missing_item"], f"({item['ecosystem']})")
        print("B2–B3 - Configurații:", report["active"], "| Declarații:", report["declared_in"])
        if report["unreadable"]:
            print("  Nu am putut verifica:", report["unreadable"])
        verdict = {True: "posibilă lipsă", False: "declarație găsită", None: "date insuficiente"}
        if item["resource_type"] == "file":
            verdict[False] = "cale prezentă în inventar"
        print("B4 - Verdict:", verdict[report["mismatch_detected"]])
        for path, info in report["ranking"].items():
            print(f"  {info['score']:.4f}  {path}  {info['reason']}")
    elif report:
        print("B - Nu s-a recunoscut o resursă lipsă.")
    if flags.execution_relevance and flags.missing_information:
        print("A+B - Clasament combinat")
        for path, score in result["ab"].items():
            print(f"  {score:.4f}  {path}")


def run_demos(name, flags, tree=False):
    cases = json.loads((ROOT / "sample_logs/cases.json").read_text(encoding="utf-8"))
    if name != "all":
        if name not in cases:
            raise ValueError("Alege all sau " + ", ".join(cases))
        cases = {name: cases[name]}
    passed = 0
    for label, case in cases.items():
        title = "mixed · Python + TypeScript (npm)" if label == "mixed" else label
        print(f"\n--- {title} ---")
        log = (ROOT / "sample_logs" / case["log"]).read_text(encoding="utf-8")
        result = analyze_job(ROOT / "sample_repositories" / case["repo"], log, flags)
        display(result, flags, verbose=False, tree=tree)
        ok = case["technology"] in result["technologies"]
        if flags.execution_relevance:
            ok &= case["a_file"] in result["a"]
        if flags.missing_information:
            report = result["b"]
            ok &= report["mismatch_detected"] is case["mismatch"]
            ok &= case["b_file"] in report["ranking"]
        if flags.execution_relevance and flags.missing_information:
            ok &= set(result["ab"]) == set(result["a"]) | set(result["b"]["ranking"])
        print("OK" if ok else "REZULTAT NEAȘTEPTAT")
        passed += int(ok)
    print(f"\nDemo: {passed}/{len(cases)} cazuri verificate.")
    if passed != len(cases):
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description="Testează local strategiile A și B.")
    parser.add_argument("--bfs", nargs="?", const="mixed", choices=["mixed", "python"],
                        help="Arbori și scoruri pentru Python + TypeScript sau pentru exemplul Python.")
    parser.add_argument("--mode", choices=["a", "b", "ab"], help="Suprascrie strategiile pentru o rulare.")
    parser.add_argument("--repo", type=Path, help="Repository local")
    parser.add_argument("--log", type=Path, help="Logul jobului")
    parser.add_argument("--demo", nargs="?", const="all", help="Rulează toate exemplele sau un singur caz.")
    parser.add_argument("--tree", action="store_true", help="Arbori BFS și scoruri A, implicit la --bfs.")
    args = parser.parse_args()
    if args.demo and (args.repo or args.log or args.bfs):
        parser.error("--demo nu poate fi combinat cu --repo, --log sau --bfs.")
    # Refolosim perechea repository/log din cases.json pentru exemplul mixt.
    if args.bfs == "mixed":
        args.demo = "mixed"
        args.tree = True
        args.mode = args.mode or "a"
    if args.demo and not args.mode:
        args.mode = "ab"
    if bool(args.repo) != bool(args.log) or (args.bfs and args.repo):
        parser.error("Folosește --repo și --log împreună, fără --bfs.")
    try:
        flags = load_feature_flags()
    except (OSError, ValueError) as error:
        parser.error(f"feature_flags.json: {error}")

    if args.mode:
        flags = replace(flags, execution_relevance="a" in args.mode, missing_information="b" in args.mode)
    if args.tree and not flags.execution_relevance:
        parser.error("--tree necesită strategia A. Folosește --mode a sau --mode ab.")
    if not flags.execution_relevance and not flags.missing_information:
        print("Strategiile A și B sunt dezactivate.")
        return
    # Run din VS Code pornește main.py fără argumente. Respectăm feature_flags.json.
    if not (args.demo or args.bfs or args.repo):
        args.demo = "mixed"
        args.tree = flags.execution_relevance
    if args.demo:
        try:
            run_demos(args.demo, flags, tree=args.tree)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        return

    if args.bfs:
        repo_path = ROOT / "sample_repositories/bfs_demo"
        # Două comenzi pentru a testa bonusul când un fișier are mai multe origini.
        log = (
            "Run python auth.py\n"
            "Process completed with exit code 0\n"
            "Run python app.py\n"
            "##[error]Process completed with exit code 1.\n"
        )
        print("Log simulat pentru bfs_demo")
    else:
        repo_path = args.repo
        log_path = args.log
        log = log_path.read_text(encoding="utf-8")
        print(f"Log: {log_path}")

    print(f"Repository: {repo_path}")

    display(analyze_job(repo_path, log, flags), flags, tree=args.bfs or args.tree)


if __name__ == "__main__":
    if isinstance(sys.stdout, TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
