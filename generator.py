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
    """将 Excel/CSV 单元格值统一为去空白的字符串。"""
    return "" if value is None else str(value).strip()


def resolve(base: Path, value: str) -> Path:
    """将 profile 中的相对路径解析为绝对路径。"""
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
        rows = [
            (line_no, {clean(key): clean(value) for key, value in row.items()})
            for line_no, row in enumerate(reader, start=2)
        ]
    return headers, rows


def read_xlsx(path: Path, source: dict[str, Any]) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    workbook = load_workbook(path, data_only=True, read_only=False)
    try:
        worksheet = workbook[source["sheet"]]
    except KeyError as error:
        raise ValueError(f"{path}: 不存在 Sheet {source['sheet']!r}") from error

    table_name = source.get("table")
    if table_name:
        table = worksheet.tables.get(table_name)
        if table is None:
            raise ValueError(f"{path}: Sheet {worksheet.title!r} 中不存在表格 {table_name!r}")
        min_col, min_row, max_col, max_row = range_boundaries(table.ref)
    else:
        min_col = 1
        min_row = int(source.get("header_row", 1))
        max_col = worksheet.max_column
        max_row = worksheet.max_row

    headers = [
        clean(worksheet.cell(min_row, column).value)
        for column in range(min_col, max_col + 1)
    ]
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
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return read_csv(path)
    if suffix == ".xlsx":
        return read_xlsx(path, source)
    raise ValueError(f"不支持的输入文件类型：{path.suffix}（仅支持 .xlsx 与 .csv）")


def require_columns(headers: list[str], fields: dict[str, dict[str, Any]]) -> None:
    missing = sorted({rule["column"] for rule in fields.values()} - set(headers))
    if missing:
        raise ValueError(f"输入表缺少配置列：{', '.join(missing)}")


def skip_row(raw: dict[str, str], rule: Any) -> bool:
    if not rule:
        return False
    columns = [rule] if isinstance(rule, str) else rule
    return all(not raw.get(column, "") for column in columns)


def normalize(
    raw_rows: list[tuple[int, dict[str, str]]], profile: dict[str, Any]
) -> list[dict[str, str | int | bool]]:
    fields = profile["fields"]
    skip_if_empty = profile.get("rows", {}).get("skip_if_empty")
    records: list[dict[str, str | int | bool]] = []
    errors: list[str] = []

    for source_row, raw in raw_rows:
        if skip_row(raw, skip_if_empty):
            continue

        record: dict[str, str | int | bool] = {"source_row": source_row}
        invalid = False
        for field_name, rule in fields.items():
            value = clean(raw.get(rule["column"]))
            if not value and "default" in rule:
                value = clean(rule["default"])

            if rule.get("required") and not value:
                errors.append(f"第 {source_row} 行：列 {rule['column']!r} 为必填字段")
                invalid = True
                continue

            allowed = rule.get("enum")
            if value and allowed and value not in allowed:
                errors.append(
                    f"第 {source_row} 行：列 {rule['column']!r} 的值 {value!r} 不合法，允许值：{allowed}"
                )
                invalid = True
                continue

            mapping = rule.get("map")
            if value and mapping is not None:
                if value not in mapping:
                    errors.append(
                        f"第 {source_row} 行：列 {rule['column']!r} 的值 {value!r} 未配置 map"
                    )
                    invalid = True
                    continue
                value = clean(mapping[value])

            record[field_name] = value

        if not invalid:
            records.append(record)

    for fields_to_check in profile.get("unique", []):
        seen: dict[tuple[Any, ...], int] = {}
        for record in records:
            values = tuple(record.get(field, "") for field in fields_to_check)
            if not all(values):
                continue
            if values in seen:
                errors.append(
                    f"第 {record['source_row']} 行：唯一键 {fields_to_check} 的值 {values} 重复，"
                    f"首次出现于第 {seen[values]} 行"
                )
            else:
                seen[values] = int(record["source_row"])

    if errors:
        raise ValueError("校验失败：\n" + "\n".join(errors))

    order_by = profile.get("order_by", [])
    return sorted(records, key=lambda item: tuple(str(item.get(key, "")) for key in order_by))


def build_context(records: list[dict[str, str | int | bool]], profile: dict[str, Any]) -> dict[str, Any]:
    group_by = profile.get("group_by")
    groups: dict[str, list[dict[str, str | int | bool]]] = defaultdict(list)
    if group_by:
        for record in records:
            groups[str(record.get(group_by, ""))].append(record)
    else:
        groups["all"] = records

    configured_order = profile.get("section_order", [])
    group_order = [key for key in configured_order if key in groups]
    group_order.extend(sorted(key for key in groups if key not in group_order))
    titles = profile.get("section_titles", {})
    sections = [{"title": titles.get(key, key), "gpios": groups[key]} for key in group_order]

    for index, record in enumerate(records):
        record["is_last"] = index == len(records) - 1

    return {"rows": records, "sections": sections}


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run(profile_path: Path) -> tuple[Path, Path]:
    profile_path = profile_path.resolve()
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    base = profile_path.parent
    source = profile["source"]

    headers, raw_rows = read_rows(resolve(base, source["path"]), source)
    require_columns(headers, profile["fields"])
    context = build_context(normalize(raw_rows, profile), profile)

    output = profile["output"]
    template_path = resolve(base, output["template"])
    environment = Environment(
        loader=FileSystemLoader(template_path.parent),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    rendered = environment.get_template(template_path.name).render(context)

    json_path = resolve(base, output["json_path"])
    code_path = resolve(base, output["code_path"])
    write_text(json_path, json.dumps(context, ensure_ascii=False, indent=2) + "\n")
    write_text(code_path, rendered)
    return json_path, code_path


def main() -> None:
    parser = argparse.ArgumentParser(description="XLSX/CSV 到 JSON/Jinja2 代码生成器")
    parser.add_argument("profile", type=Path, help="profile JSON 文件路径")
    args = parser.parse_args()

    try:
        json_path, code_path = run(args.profile)
    except (KeyError, OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(str(error)) from error

    print(f"标准 JSON：{json_path}")
    print(f"生成代码：{code_path}")


if __name__ == "__main__":
    main()
