---
name: table-codegen
description: 将一个或多个 XLSX/CSV Sheet 通过本仓库 profile 转为已校验的分类 JSON 或合并 JSON，并用 Jinja2 渲染 C、H 或其他文本代码。用户要求接入多 Sheet 表格、配置列别名或条件校验、创建/修订代码模板、排查表格到代码的生成错误时使用。
---

# 表格代码生成

使用仓库根目录的 `generator.py`。唯一正式路径是：`表格 -> datasets -> JSON -> Jinja2 -> 代码`。

不要手工修改 `generated/` 文件；不要在 Jinja2 中做数据校验或中文值到 C 枚举的转换。

## 接入或修改数据集

1. 检查每个输入 Sheet/CSV 的表头、表格名和现有 C/H 代码约定。
2. 在 profile 的 `datasets` 中为每份数据添加一个 ASCII 名称，如 `gpio`、`irq`。
   - `source` 指向 XLSX Sheet/Excel Table 或 CSV。
   - `fields` 把源列映射到 ASCII 标准字段；`column` 可以是中文列名或别名数组。
   - 为业务数据配置 `required`、`default`、`enum`、`map`、`unique` 与 `rows.skip_if_empty`。
   - 不要猜测宏名、枚举或字段语义；从现有代码或用户提供的规则中复用。
3. 需要条件必填时，在顶层 `checks` 添加 `required_when`。条件字段和值必须是映射后的标准字段值。
4. 在 `output` 中始终配置合并 `json_path`；需要分类 JSON 时配置 `dataset_json_paths`；每个代码文件用一项 `templates`。
5. 模板通过 `datasets.<名称>` 使用数据，例如 `datasets.gpio.rows`。不要在模板直接使用中文 Excel 表头。
6. 执行并检查：

   ```text
   python generator.py profiles/<业务>.json
   python -m unittest discover -s tests -v
   ```

7. 先检查合并 JSON 和分类 JSON；再检查每个生成代码文件。

## 定位错误

- 必填、枚举、唯一性或条件校验失败：修复源表数据，或确认 profile 规则是否错误。
- 提示别名列都不存在：修复 `column` 字符串/数组；不要在模板中绕过它。
- JSON 正确但代码格式/结构错误：修复相应 `.j2` 模板。
- 同一转换规则被至少两个数据集复用时，才在 `generator.py` 添加小而通用的能力和测试。

## 约束

- `map` 存在时，所有非空源值必须显式映射；缺失映射必须失败。
- 同一输入、profile 和模板必须产生相同输出。
- 生成成功前不得写出部分代码文件。
