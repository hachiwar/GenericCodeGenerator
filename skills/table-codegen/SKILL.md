---
name: table-codegen
description: 将 XLSX 或 CSV 业务表格通过本仓库的 profile 转为已校验的标准 JSON，并用 Jinja2 渲染 C、H 或其他文本代码。用户要求接入新的业务表格、修改列映射或校验规则、创建或修订代码模板、排查表格到代码的生成错误时使用。
---

# 表格代码生成

使用仓库根目录的 `generator.py`。它是唯一正式生成路径：`表格 -> 标准 JSON -> Jinja2 -> 代码`。

不要在生成代码中手工修复数据，也不要让 Jinja2 承担数据校验或枚举转换。

## 接入新业务表格

1. 检查目标 XLSX/CSV、同类 C/H 代码和已有 profile。先确认 Sheet、Excel Table 名（如有）、表头和输出文件。
2. 在 `profiles/` 新建或修改一个 JSON profile。
   - `source`：填写输入路径；XLSX 必须填写 `sheet`，可选填写 `table`；CSV 不填写 `sheet` 和 `table`。
   - `fields`：每个规范字段填写准确的 `column`、`required`、`default`、`enum` 和 `map`。
   - `unique`：填写真实的业务唯一键，例如 `macro_name` 或 `port_id + pin`。
   - `rows.skip_if_empty`：填写可安全跳过空行的源列名；不要跳过必需业务数据。
   - `group_by`、`section_order` 和 `section_titles`：仅用于输出分段和排序。
3. 在 `templates/` 新建或修改 `.j2` 模板。模板只能使用标准 JSON 的字段，例如 `gpio.direction_enum`；不要再次把“输出”转换为 `BSP_GPIO_DIR_OUTPUT`。
4. 执行：

   ```text
   python generator.py profiles/<业务名>.json
   ```

5. 先检查 `*.normalized.json`，确认数据、默认值、映射、排序和分组；再检查生成代码。
6. 执行回归检查：

   ```text
   python -m unittest discover -s tests -v
   ```

## 判断问题归属

- 表格值不符合 `enum`、必填或唯一性：修复表格数据。
- 列名、默认值、允许值或枚举映射不正确：修复 profile。
- JSON 正确但代码布局或结构错误：修复 Jinja2 模板。
- 多个业务均需同一类转换：在 `generator.py` 增加小而通用的能力，并补充测试；不要为单一业务写特殊分支。

## 约束

- 不猜测 C 枚举、宏名或业务语义；从现有代码或用户确认的信息中复用。
- 配置中有 `map` 时，源值必须显式列出；缺失映射应让生成失败。
- 保持“相同表格 + 相同 profile + 相同模板 = 相同输出”。
- 生成成功前不得覆盖人工维护的源代码；输出只写入 profile 指定的生成目录。
- 不手工编辑 `generated/` 下的文件；修改源表、profile 或模板后重新生成。
