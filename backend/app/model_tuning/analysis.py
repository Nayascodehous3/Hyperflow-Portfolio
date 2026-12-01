"""Read Python syntax into a small, closed experiment description. Never load user modules."""
import ast
from dataclasses import dataclass
from functools import lru_cache
import json


@dataclass(eq=False)
class Call:
    name: str
    args: list
    kwargs: dict
    line: int
    owner: object = None


@dataclass(eq=False)
class Part:
    source: object
    index: object


@dataclass
class Symbol:
    name: str


@lru_cache(maxsize=1)
def catalog():
    try:
        from sklearn.utils import all_estimators
    except ModuleNotFoundError as exc:
        if exc.name == "sklearn":
            return {}
        raise
    result = {}
    for kind in ("classifier", "regressor", "transformer"):
        for name, cls in all_estimators(type_filter=kind):
            module = cls.__module__.split("._")[0]
            result.setdefault(module + "." + name, (cls, kind))
    return result


LOADERS = {"sklearn.datasets.load_" + n for n in ("wine", "iris", "digits", "breast_cancer", "diabetes")}
SCORES = {"accuracy_score": "max", "balanced_accuracy_score": "max", "f1_score": "max",
          "precision_score": "max", "recall_score": "max", "r2_score": "max",
          "mean_squared_error": "min", "mean_absolute_error": "min"}
PIPE = "sklearn.pipeline.make_pipeline"
SPLIT = "sklearn.model_selection.train_test_split"
HOOKS = {"prepare_data", "create_model", "train", "evaluate"}


def literal(value):
    if isinstance(value, (Call, Part, Symbol)):
        raise ValueError("A setting depends on executable code.")
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError("A setting is not a finite JSON literal.") from None
    return value


def contract_metadata(tree):
    functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "HYPERFLOW" for t in n.targets):
            meta = ast.literal_eval(n.value)
            if not isinstance(meta, dict) or not isinstance(meta.get("params"), dict):
                raise ValueError("HYPERFLOW must declare a literal params dictionary.")
            metrics = meta.get("metrics")
            if not isinstance(metrics, dict) or not metrics or any(v not in ("min", "max") for v in metrics.values()):
                raise ValueError("Declare each contract metric with direction 'min' or 'max'.")
            if any(not isinstance(k, str) or not k for k in [*metrics, *meta["params"]]):
                raise ValueError("Contract parameter and metric names must be nonempty strings.")
            if HOOKS - functions:
                raise ValueError("Missing contract functions: " + ", ".join(sorted(HOOKS - functions)))
            model_name = meta.get("model_name")
            if model_name is not None and (not isinstance(model_name, str) or not model_name.strip()):
                raise ValueError("HYPERFLOW model_name must be a nonempty string.")
            dataset_name = meta.get("dataset_name")
            if dataset_name is not None and (not isinstance(dataset_name, str) or not dataset_name.strip()):
                raise ValueError("HYPERFLOW dataset_name must be a nonempty string.")
            dataset_source = meta.get("dataset_source", "custom contract")
            if not isinstance(dataset_source, str) or not dataset_source.strip():
                raise ValueError("HYPERFLOW dataset_source must be a nonempty string.")
            if not model_name:
                factory = next((item for item in tree.body
                                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                                and item.name == "create_model"), None)
                if factory:
                    for item in ast.walk(factory):
                        if isinstance(item, ast.Return) and isinstance(item.value, ast.Call):
                            target = item.value.func
                            model_name = target.id if isinstance(target, ast.Name) else (
                                target.attr if isinstance(target, ast.Attribute) else None)
                            if model_name:
                                break
            if not model_name:
                model_name = next((item.name for item in tree.body if isinstance(item, ast.ClassDef)),
                                  "Custom model")
            if not dataset_name:
                loaders = {"load_wine": "Wine", "load_digits": "Digits", "load_iris": "Iris",
                           "load_breast_cancer": "Breast Cancer", "load_diabetes": "Diabetes"}
                for item in ast.walk(tree):
                    if isinstance(item, ast.Call):
                        target = item.func
                        name = target.id if isinstance(target, ast.Name) else (
                            target.attr if isinstance(target, ast.Attribute) else "")
                        if name in loaders:
                            dataset_name = loaders[name]
                            dataset_source = "sklearn"
                            break
            return {"id": "contract", "label": model_name, "line": n.lineno,
                    "dataset_name": dataset_name, "dataset_source": dataset_source,
                    "params": literal(meta["params"]), "metrics": metrics, "mode": "contract"}
    return None


class Analysis:
    def __init__(self):
        self.env = {}
        self.helpers = {}
        self.calls = []
        self.problems = []
        self.fits = []
        self.active_helpers = set()

    def expr(self, n, env):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return env.get(n.id, Symbol(n.id))
        if isinstance(n, ast.Attribute):
            owner = self.expr(n.value, env)
            if isinstance(owner, Symbol):
                return Symbol(owner.name + "." + n.attr)
            return Part(owner, n.attr)
        if isinstance(n, ast.Subscript):
            owner, index = self.expr(n.value, env), literal(self.expr(n.slice, env))
            return owner[index] if isinstance(owner, (dict, list, tuple)) else Part(owner, index)
        if isinstance(n, (ast.List, ast.Tuple)):
            values = [self.expr(v, env) for v in n.elts]
            return tuple(values) if isinstance(n, ast.Tuple) else values
        if isinstance(n, ast.Dict):
            result = {}
            for key, val in zip(n.keys, n.values):
                value = self.expr(val, env)
                if key is None:
                    result.update(literal(value))
                else:
                    result[literal(self.expr(key, env))] = value
            return result
        if isinstance(n, ast.UnaryOp):
            return ast.literal_eval(n)
        if not isinstance(n, ast.Call):
            raise ValueError("Unresolved expression " + type(n).__name__)
        target = self.expr(n.func, env)
        args = [self.expr(a, env) for a in n.args]
        kwargs = {}
        for kw in n.keywords:
            value = self.expr(kw.value, env)
            if kw.arg is None:
                if not isinstance(value, dict) or kwargs.keys() & value.keys():
                    raise ValueError("Unresolved or duplicate expanded arguments.")
                kwargs.update(value)
            else:
                if kw.arg in kwargs:
                    raise ValueError("Duplicate keyword argument.")
                kwargs[kw.arg] = value
        if isinstance(target, Symbol) and target.name in self.helpers:
            fn = self.helpers[target.name]
            if target.name in self.active_helpers or len(fn.body) != 1 or not isinstance(fn.body[0], ast.Return):
                raise ValueError("Helper needs an explicit execution contract.")
            if fn.decorator_list or fn.args.vararg or fn.args.kwarg or fn.args.kwonlyargs or fn.args.posonlyargs:
                raise ValueError("Unsupported helper signature.")
            names = [a.arg for a in fn.args.args]
            bound = dict(zip(names[len(names)-len(fn.args.defaults):], [self.expr(v, env) for v in fn.args.defaults]))
            if len(args) > len(names) or set(kwargs) - set(names) or set(names[:len(args)]) & kwargs.keys():
                raise ValueError("Unresolved helper call.")
            bound.update(zip(names, args))
            bound.update(kwargs)
            if bound.keys() != set(names):
                raise ValueError("Missing helper argument.")
            self.active_helpers.add(target.name)
            try:
                return self.expr(fn.body[0].value, {**env, **bound})
            finally:
                self.active_helpers.remove(target.name)
        name = target.name if isinstance(target, Symbol) else getattr(target, "index", "?")
        owner = target.source if isinstance(target, Part) else None
        call = Call(name, args, kwargs, n.lineno, owner)
        self.calls.append(call)
        if name == "fit":
            self.fits.append(call)
        return call

    def statement(self, n):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for alias in n.names:
                if isinstance(n, ast.ImportFrom):
                    if n.level or alias.name == "*":
                        raise ValueError("Relative or star import requires review.")
                    name = f"{n.module}.{alias.name}"
                    self.env[alias.asname or alias.name] = Symbol(name)
                else:
                    self.env[alias.asname or alias.name.split(".")[0]] = Symbol(
                        alias.name if alias.asname else alias.name.split(".")[0])
            return
        if isinstance(n, ast.FunctionDef):
            if any(not isinstance(node, (ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.UnaryOp, ast.Load, ast.USub, ast.UAdd))
                   for value in n.args.defaults for node in ast.walk(value)):
                raise ValueError("Dynamic helper defaults require a contract.")
            self.helpers[n.name] = n
            self.env[n.name] = Symbol(n.name)
            if n.decorator_list:
                raise ValueError("Decorated helper requires a contract.")
            return
        if isinstance(n, ast.Expr):
            self.expr(n.value, self.env)
            return
        if not isinstance(n, (ast.Assign, ast.AnnAssign)):
            raise ValueError("Unsupported statement " + type(n).__name__)
        value = self.expr(n.value, self.env)
        for target in n.targets if isinstance(n, ast.Assign) else [n.target]:
            if isinstance(target, ast.Name):
                self.env[target.id] = value
            elif isinstance(target, (ast.Tuple, ast.List)) and all(isinstance(v, ast.Name) for v in target.elts):
                for i, v in enumerate(target.elts):
                    self.env[v.id] = Part(value, i)
            else:
                raise ValueError("Mutation or complex assignment requires a contract.")


def data_recipe(split):
    if not isinstance(split, Call) or split.name != SPLIT or len(split.args) != 2:
        raise ValueError("Expected an identifiable train_test_split(X, y, ...).")
    x, y = split.args
    if not isinstance(x, (Call, Part)) or not isinstance(y, Part):
        raise ValueError("Unresolved features or targets.")
    if isinstance(x, Part) and x.source is y.source and isinstance(x.source, Call) and x.source.name in LOADERS:
        load = x.source
        if load.args or load.kwargs != {"return_X_y": True} or (x.index, y.index) != (0, 1):
            raise ValueError("Unsupported dataset loader options.")
        dataset = {"loader": load.name}
    elif isinstance(x, Call) and x.name == "drop" and x.owner is y.source and isinstance(x.owner, Call):
        csv = x.owner
        if (csv.name != "pandas.read_csv" or len(csv.args) != 1 or csv.kwargs or not isinstance(csv.args[0], str)
                or not isinstance(y.index, str) or x.args or x.kwargs != {"columns": [y.index]}):
            raise ValueError("CSV needs a literal local path and an explicit target column.")
        dataset = {"csv": csv.args[0], "target": y.index}
    else:
        raise ValueError("Dataset or preprocessing needs a contract.")
    options = dict(split.kwargs)
    strat = options.pop("stratify", None)
    if strat is not None and strat is not y:
        raise ValueError("Unsupported stratification expression.")
    if set(options) - {"random_state", "test_size", "train_size", "shuffle"}:
        raise ValueError("Unsupported split settings.")
    if options.get("shuffle", True) and type(options.get("random_state")) is not int:
        raise ValueError("A reproducible shuffled split needs an explicit integer seed.")
    return dataset, literal(options), strat is not None


def is_part(value, source, index):
    return isinstance(value, Part) and value.source is source and value.index == index


def recipe(fit, analysis):
    model = fit.owner
    if not isinstance(model, Call) or len(fit.args) != 2 or fit.kwargs or not isinstance(fit.args[0], Part):
        raise ValueError("Training arguments require a contract.")
    split = fit.args[0].source
    if not is_part(fit.args[0], split, 0) or not is_part(fit.args[1], split, 2):
        raise ValueError("Fit data do not match training rows.")
    dataset, options, strat = data_recipe(split)
    steps = model.args if model.name == PIPE else [model]
    if not steps or (model.name == PIPE and model.kwargs):
        raise ValueError("Unsupported pipeline options.")
    if sum(other.owner is model for other in analysis.fits) != 1:
        raise ValueError("Repeated fitting of the same model requires a contract.")
    spec = []
    for i, step in enumerate(steps):
        if not isinstance(step, Call) or step.name not in catalog() or step.args:
            raise ValueError("Unresolved estimator or positional constructor arguments.")
        cls, kind = catalog()[step.name]
        if i == len(steps)-1 and kind not in ("classifier", "regressor"):
            raise ValueError("Final step is not a classifier or regressor.")
        if i < len(steps)-1 and not hasattr(cls, "transform"):
            raise ValueError("Unsupported transformer.")
        spec.append({"class": step.name, "params": literal(step.kwargs)})
    metrics = {}
    for call in analysis.calls:
        name = str(call.name).removeprefix("sklearn.metrics.")
        if call.name != "sklearn.metrics." + name or name not in SCORES:
            continue
        predictions = [arg for arg in (*call.args, *call.kwargs.values())
                       if isinstance(arg, Call) and arg.owner is model]
        if not predictions:
            continue
        if len(call.args) != 2:
            raise ValueError("Explicit scoring needs positional labels and predictions or a contract.")
        truth, pred = call.args
        if (is_part(truth, split, 3) and isinstance(pred, Call) and pred.name == "predict" and
                pred.owner is model and len(pred.args) == 1 and not pred.kwargs and is_part(pred.args[0], split, 1)):
            if name in metrics and metrics[name] != call.kwargs:
                raise ValueError("One metric is calculated with different options.")
            metrics[name] = literal(call.kwargs)
        else:
            raise ValueError("Explicit scores must use this model's test predictions and labels.")
    task = catalog()[steps[-1].name][1]
    defaults = ({"accuracy_score": {}, **{name: {"average": "weighted", "zero_division": 0}
                 for name in ("precision_score", "recall_score", "f1_score")}} if task == "classifier"
                else {"mean_absolute_error": {}, "mean_squared_error": {}})
    for name, options_for_metric in defaults.items():
        metrics.setdefault(name, options_for_metric)
    return {"task": task, "steps": spec, "pipeline": model.name == PIPE, "dataset": dataset, "split": options,
            "stratify": strat, "metrics": metrics}


def analyze(source):
    tree = ast.parse(source)
    contract = contract_metadata(tree)
    a = Analysis()
    for node in tree.body:
        try:
            a.statement(node)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            a.problems.append(f"Line {node.lineno}: {exc}")
    known = set(catalog()) | LOADERS | {PIPE, SPLIT, "pandas.read_csv", "drop", "fit", "predict",
                                        "round", "float", "print", "json.dumps"}
    known.update("sklearn.metrics." + key for key in SCORES)
    for call in a.calls:
        if call.name == "drop" and (call.args or set(call.kwargs) != {"columns"}):
            a.problems.append(f"Line {call.line}: unsupported column transformation.")
        if call.name not in known:
            a.problems.append(f"Line {call.line}: unresolved call {call.name}")
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                if name.split(".")[0] not in {"sklearn", "pandas", "numpy", "json", "math", "typing"}:
                    a.problems.append(f"Line {node.lineno}: external import {name} requires review.")
    models = []
    for index, fit in enumerate(a.fits):
        model = fit.owner
        entry = {"id": f"fit-{index}-{fit.line}", "line": fit.line, "label": getattr(model, "name", "unresolved"),
                 "variable": next((k for k,v in a.env.items() if v is model), None)}
        try:
            spec = recipe(fit, a)
            entry.update(label=spec["steps"][-1]["class"], recipe=spec,
                         metrics={k: SCORES[k] for k in spec["metrics"]},
                         mode="inspect" if a.problems else "automatic")
        except (ValueError, TypeError, AttributeError) as exc:
            entry.update(mode="inspect", reason=str(exc))
        models.append(entry)
    if contract:
        models.insert(0, contract)
    classes = [{"name": n.name, "line": n.lineno, "bases": [ast.unparse(b) for b in n.bases]}
               for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    for cls in classes:
        if any(call.name == cls["name"] for call in a.calls):
            models.append({"id": f"class-{cls['line']}", "label": cls["name"], "line": cls["line"],
                           "mode": "inspect", "reason": "User-defined class. Use the script contract for execution."})
    evidence = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            raw = ast.unparse(n.func)
            if any(word in raw.lower() for word in ("optim", "loss", "data", "scheduler", "metric", "score", "split", "fit", "predict", "conv", "entropy", "pool", "pipeline")):
                evidence.append({"line": n.lineno, "call": raw[:160], "keywords": [k.arg for k in n.keywords],
                                 "literals": {k.arg: k.value.value for k in n.keywords if isinstance(k.value, ast.Constant)
                                              and type(k.value.value) in (int, float, bool)}})
        elif isinstance(n, ast.For) and isinstance(n.iter, ast.Call):
            evidence.append({"line": n.lineno, "loop": ast.unparse(n.iter)[:160]})
    imports = {alias.name.split(".")[0] for n in tree.body if isinstance(n, ast.Import) for alias in n.names}
    imports.update((n.module or "").split(".")[0] for n in tree.body if isinstance(n, ast.ImportFrom))
    return {"frameworks": sorted(imports & {"sklearn", "torch", "tensorflow", "keras", "xgboost"}), "models": models, "classes": classes, "training_evidence": evidence[:150],
            "imports": [ast.unparse(n) for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))],
            "unresolved": list(dict.fromkeys(a.problems))}
