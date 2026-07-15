"""将 XLSX/CSV 按 profile 转为标准 JSON，并渲染 Jinja2 代码。"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries


def clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def resolve(base: Path, value: str) -> Path:
    return (base / value).resolve()


def check_headers(headers: list[str], path: Path) -> None:
    if not headers or any(not header for header in headers):
        raise ValueError(f"{path}: 表头不能为空")
    if len(headers) != len(set(headers)):
        raise ValueError(f"{path}: 表头存在重复列名")


def read_csv(path: Path) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        headers = [clean(header) for header in (reader.fieldnames or [])]
        check_headers(headers, path)
        return headers, [
            (line_no, {clean(key): clean(value) for key, value in row.items()})
            for line_no, row in enumerate(reader, start=2)
        ]


def read_xlsx(path: Path, source: dict[str, Any]) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    workbook = load_workbook(path, data_only=True, read_only=False)
    try:
        worksheet = workbook[source["sheet"]]
    except KeyError as error:
        raise ValueError(f"{path}: 不存在 Sheet {source['sheet']!r}") from error

    if table_name := source.get("table"):
        table = worksheet.tables.get(table_name)
        if table is None:
            raise ValueError(f"{path}: Sheet {worksheet.title!r} 中不存在表格 {table_name!r}")
        min_col, min_row, max_col, max_row = range_boundaries(table.ref)
    else:
        min_col, min_row = 1, int(source.get("header_row", 1))
        max_col, max_row = worksheet.max_column, worksheet.max_row

    headers = [clean(worksheet.cell(min_row, column).value) for column in range(min_col, max_col + 1)]
    check_headers(headers, path)
    rows = []
    for row_no in range(min_row + 1, max_row + 1):
        row = {
            headers[index]: clean(worksheet.cell(row_no, column).value)
            for index, column in enumerate(range(min_col, max_col + 1))
        }
        if any(row.values()):
            rows.append((row_no, row))
    return headers, rows


def read_rows(path: Path, source: dict[str, Any]) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    if path.suffix.lower() == ".csv":
        return read_csv(path)
    if path.suffix.lower() == ".xlsx":
        return read_xlsx(path, source)
    raise ValueError(f"不支持的输入文件类型：{path.suffix}（仅支持 .xlsx 与 .csv）")


def column_candidates(rule: dict[str, Any]) -> list[str]:
    value = rule["column"]
    candidates = [value] if isinstance(value, str) else value
    if not isinstance(candidates, list) or not all(isinstance(item, str) for item in candidates):
        raise ValueError("fields.<字段>.column 必须是列名字符串或列名别名数组")
    return candidates


def resolve_columns(headers: list[str], fields: dict[str, dict[str, Any]], dataset: str) -> dict[str, str]:
    resolved = {}
    for name, rule in fields.items():
        candidates = column_candidates(rule)
        column = next((candidate for candidate in candidates if candidate in headers), None)
        if column is None:
            raise ValueError(f"[{dataset}] 缺少字段 {name!r} 的列，允许列名：{candidates}")
        resolved[name] = column
    return resolved


def skip_row(raw: dict[str, str], rule: Any) -> bool:
    if not rule:
        return False
    columns = [rule] if isinstance(rule, str) else rule
    return all(not raw.get(column, "") for column in columns)


def normalize(
    raw_rows: list[tuple[int, dict[str, str]]],
    dataset: str,
    config: dict[str, Any],
    columns: dict[str, str],
) -> list[dict[str, str | int | bool]]:
    records: list[dict[str, str | int | bool]] = []
    errors: list[str] = []
    fields = config["fields"]

    for source_row, raw in raw_rows:
        if skip_row(raw, config.get("rows", {}).get("skip_if_empty")):
            continue

        record: dict[str, str | int | bool] = {"source_row": source_row}
        invalid = False
        for field_name, rule in fields.items():
            column = columns[field_name]
            value = clean(raw.get(column))
            if not value and "default" in rule:
                value = clean(rule["default"])
            if rule.get("required") and not value:
                errors.append(f"[{dataset}] 第 {source_row} 行：列 {column!r} 为必填字段")
                invalid = True
                continue
            if value and (allowed := rule.get("enum")) and value not in allowed:
                errors.append(f"[{dataset}] 第 {source_row} 行：列 {column!r} 的值 {value!r} 不合法，允许值：{allowed}")
                invalid = True
                continue
            if value and (mapping := rule.get("map")) is not None:
                if value not in mapping:
                    errors.append(f"[{dataset}] 第 {source_row} 行：列 {column!r} 的值 {value!r} 未配置 map")
                    invalid = True
                    continue
                value = clean(mapping[value])
            record[field_name] = value
        if not invalid:
            records.append(record)

    for unique_fields in config.get("unique", []):
        seen: dict[tuple[Any, ...], int] = {}
        for record in records:
            values = tuple(record.get(field, "") for field in unique_fields)
            if not all(values):
                continue
            if values in seen:
                errors.append(
                    f"[{dataset}] 第 {record['source_row']} 行：唯一键 {unique_fields} 的值 {values} 重复，"
                    f"首次出现于第 {seen[values]} 行"
                )
            else:
                seen[values] = int(record["source_row"])
    if errors:
        raise ValueError("校验失败：\n" + "\n".join(errors))

    return sorted(records, key=lambda item: tuple(str(item.get(key, "")) for key in config.get("order_by", [])))


def build_dataset(records: list[dict[str, str | int | bool]], config: dict[str, Any]) -> dict[str, Any]:
    group_by = config.get("group_by")
    groups: dict[str, list[dict[str, str | int | bool]]] = defaultdict(list)
    for record in records:
        groups[str(record.get(group_by, "")) if group_by else "all"].append(record)

    configured_order = config.get("section_order", [])
    group_order = [key for key in configured_order if key in groups]
    group_order.extend(sorted(key for key in groups if key not in group_order))
    titles = config.get("section_titles", {})
    sections = [{"title": titles.get(key, key), "rows": groups[key]} for key in group_order]
    for index, record in enumerate(records):
        record["is_last"] = index == len(records) - 1
    return {"rows": records, "sections": sections}


def matches(record: dict[str, Any], condition: dict[str, Any], dataset: str) -> bool:
    field = condition["field"]
    if field not in record:
        raise ValueError(f"[{dataset}] 条件字段 {field!r} 不存在")
    if "equals" in condition:
        return record[field] == condition["equals"]
    if "not_equals" in condition:
        return record[field] != condition["not_equals"]
    raise ValueError(f"[{dataset}] 条件必须包含 equals 或 not_equals")


def validate_checks(datasets: dict[str, dict[str, Any]], checks: list[dict[str, Any]]) -> None:
    errors = []
    for check in checks:
        if check.get("type") != "required_when":
            raise ValueError(f"不支持的条件校验类型：{check.get('type')!r}")
        dataset = check["dataset"]
        field = check["field"]
        if dataset not in datasets:
            raise ValueError(f"条件校验引用了不存在的数据集：{dataset!r}")
        for record in datasets[dataset]["rows"]:
            if matches(record, check["when"], dataset) and not clean(record.get(field)):
                errors.append(f"[{dataset}] 第 {record['source_row']} 行：条件满足时字段 {field!r} 为必填")
    if errors:
        raise ValueError("校验失败：\n" + "\n".join(errors))


def dataset_configs(profile: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if "datasets" in profile:
        return profile["datasets"]
    # 兼容旧版单 Sheet profile。
    return {"default": profile}


def output_configs(output: dict[str, Any]) -> list[dict[str, str]]:
    if "templates" in output:
        return output["templates"]
    return [{"template": output["template"], "code_path": output["code_path"]}]


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run(profile_path: Path) -> tuple[Path, list[Path]]:
    profile_path = profile_path.resolve()
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    base = profile_path.parent
    datasets = {}
    for name, config in dataset_configs(profile).items():
        source = config["source"]
        headers, raw_rows = read_rows(resolve(base, source["path"]), source)
        columns = resolve_columns(headers, config["fields"], name)
        datasets[name] = build_dataset(normalize(raw_rows, name, config, columns), config)

    validate_checks(datasets, profile.get("checks", []))
    context = {"datasets": datasets}
    if len(datasets) == 1:
        context.update(next(iter(datasets.values())))

    output = profile["output"]
    dataset_json_paths = output.get("dataset_json_paths", {})
    unknown_datasets = sorted(set(dataset_json_paths) - set(datasets))
    if unknown_datasets:
        raise ValueError(f"dataset_json_paths 引用了不存在的数据集：{', '.join(unknown_datasets)}")
    rendered_outputs = []
    for target in output_configs(output):
        template_path = resolve(base, target["template"])
        environment = Environment(loader=FileSystemLoader(template_path.parent), undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)
        rendered_outputs.append((resolve(base, target["code_path"]), environment.get_template(template_path.name).render(context)))

    json_path = resolve(base, output["json_path"])
    write_text(json_path, json.dumps(context, ensure_ascii=False, indent=2) + "\n")
    for code_path, rendered in rendered_outputs:
        write_text(code_path, rendered)
    for name, path in dataset_json_paths.items():
        write_text(resolve(base, path), json.dumps(datasets[name], ensure_ascii=False, indent=2) + "\n")
    return json_path, [path for path, _ in rendered_outputs]


def main() -> None:
    parser = argparse.ArgumentParser(description="XLSX/CSV 到 JSON/Jinja2 代码生成器")
    parser.add_argument("profile", type=Path, help="profile JSON 文件路径")
    args = parser.parse_args()
    try:
        json_path, code_paths = run(args.profile)
    except (KeyError, OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(str(error)) from error
    print(f"合并 JSON：{json_path}")
    for code_path in code_paths:
        print(f"生成代码：{code_path}")


if __name__ == "__main__":
    main()
