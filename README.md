# Generic Code Generator

将 Excel（`.xlsx`）或 CSV（`.csv`）业务配置表转换为经过校验的标准 JSON，再用 Jinja2 渲染为 C、H 或其他文本代码。

```text
XLSX / CSV -> profile JSON -> 标准 JSON -> Jinja2 -> 代码
```

## 安装与运行

```text
python -m pip install -r requirements.txt
python generator.py profiles/gpio.json
python -m unittest discover -s tests -v
```

示例会产生：

```text
generated/bsp_gpio_cfg.normalized.json
generated/bsp_gpio_cfg.c
```

`data/gpio.xlsx` 使用 `GPIO配置` Sheet 内的 `GPIO_TABLE` Excel Table；`data/gpio.csv` 是相同数据的 CSV 示例。CSV 的第一行必须是表头。

## Profile 规则

`profiles/gpio.json` 是完整示例，关键字段如下：

| 配置项 | 用途 |
|---|---|
| `source.path` | 输入 XLSX/CSV 路径，相对 profile 所在目录 |
| `source.sheet` | XLSX Sheet 名；CSV 不需要 |
| `source.table` | 可选 Excel Table 名；未设置时用 `header_row` |
| `fields` | 标准 JSON 字段与源列、必填、默认值、枚举、映射的对应关系 |
| `unique` | 唯一键，可为单字段或多字段组合 |
| `rows.skip_if_empty` | 空行跳过规则，可为一个列名或列名数组 |
| `group_by` | 输出模板分段的标准字段 |
| `output` | Jinja2 模板、标准 JSON、代码输出路径 |

字段映射示例：

```json
"direction_enum": {
  "column": "方向",
  "required": true,
  "enum": ["输入", "输出"],
  "map": {
    "输入": "BSP_GPIO_DIR_INPUT",
    "输出": "BSP_GPIO_DIR_OUTPUT"
  }
}
```

校验失败会阻止生成，且输出错误行号与原因。生成器不会写出部分 C/H 代码。

## Jinja2 模板

模板应只使用标准 JSON 字段和展示逻辑。业务转换必须在 profile 的 `map` 中完成，例如：

```jinja2
{% for section in sections %}
    /* {{ section.title }} */
{% for gpio in section.gpios %}
    { {{ gpio.port_id }}, {{ gpio.direction_enum }} }{{ "," if not gpio.is_last }}
{% endfor %}
{% endfor %}
```

## AI Skill

仓库内的 [skills/table-codegen/SKILL.md](skills/table-codegen/SKILL.md) 是中文 Skill 源码。将其安装到 Codex 的 skills 目录后，AI 可以按统一流程接入新业务表格、维护 profile/模板，并运行生成与验证。

Skill 只修改源表、profile 和模板；正式生成始终执行 `generator.py`，以确保输出可审计、可复现。
