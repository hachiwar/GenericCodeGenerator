# Generic Code Generator

将 Excel（`.xlsx`）或 CSV（`.csv`）业务表转换为经过校验的标准 JSON，再使用 Jinja2 生成 C、H 或其他文本代码。

```text
一个或多个 Sheet/CSV -> datasets -> 合并 JSON + 分类 JSON -> 一个或多个 Jinja2 模板 -> 代码
```

## 运行

```text
python -m pip install -r requirements.txt
python generator.py profiles/gpio.json
python -m unittest discover -s tests -v
```

示例 `data/gpio.xlsx` 有两个 Sheet：`GPIO配置` 和 `中断配置`。运行后会生成：

```text
generated/board.normalized.json       # 所有数据集的合并 JSON
generated/gpio.normalized.json        # GPIO 分类 JSON
generated/irq.normalized.json         # 中断分类 JSON
generated/bsp_gpio_cfg.c
generated/bsp_gpio_irq_cfg.c
```

## 多 Sheet profile

每个 `datasets.<名称>` 独立指定输入、字段映射、唯一性、排序和分组。多个数据集可读取同一个 XLSX 的不同 Sheet，也可读取不同 CSV/XLSX。

```json
{
  "datasets": {
    "gpio": {
      "source": {"path": "../data/gpio.xlsx", "sheet": "GPIO配置", "table": "GPIO_TABLE"},
      "fields": {"macro_name": {"column": ["宏定义", "GPIO宏"], "required": true}}
    },
    "irq": {
      "source": {"path": "../data/gpio.xlsx", "sheet": "中断配置", "table": "IRQ_TABLE"},
      "fields": {"handler": {"column": ["处理函数", "回调函数"], "required": true}}
    }
  }
}
```

`column` 可以是单列名，或按优先级排列的列名别名数组。第一个实际存在的列会被使用；若全部不存在，生成失败。

## 校验

单个数据集支持：

- `required`：必填字段；
- `default`：空值默认值；
- `enum`：源表允许值；
- `map`：源表值到代码枚举的精确映射；
- `unique`：单字段或联合唯一键；
- `rows.skip_if_empty`：空行跳过规则。

跨数据集配置层面目前提供最常用的条件必填校验：

```json
"checks": [{
  "type": "required_when",
  "dataset": "gpio",
  "field": "default_level_enum",
  "when": {
    "field": "direction_enum",
    "equals": "BSP_GPIO_DIR_OUTPUT"
  }
}]
```

`when` 支持 `equals` 或 `not_equals`。条件字段和值都使用**映射后的标准字段值**，因此检查与模板看到的数据一致。

## JSON 与代码输出

`output.json_path` 总是写入合并 JSON；`output.dataset_json_paths` 可按数据集另存 JSON；`output.templates` 可同时渲染多个代码文件：

```json
"output": {
  "json_path": "../generated/board.normalized.json",
  "dataset_json_paths": {"gpio": "../generated/gpio.normalized.json"},
  "templates": [
    {"template": "../templates/bsp_gpio_cfg.c.j2", "code_path": "../generated/bsp_gpio_cfg.c"}
  ]
}
```

模板上下文固定为 `datasets`。例如：

```jinja2
{% for section in datasets.gpio.sections %}
    /* {{ section.title }} */
{% for gpio in section.rows %}
    { {{ gpio.port_id }}, {{ gpio.direction_enum }} }{{ "," if not gpio.is_last }}
{% endfor %}
{% endfor %}
```

## 中文列名与 Jinja2

中文列名只出现于 profile 的 `column` 配置，例如 `"column": "宏定义"`。profile 将它规范化为 ASCII 字段名，如 `macro_name`；Jinja2 始终写 `gpio.macro_name`。

虽然 Jinja2 可用 `row["宏定义"]` 访问中文键，但不建议这样做：模板会直接耦合 Excel 表头，列名修改后难以维护。统一通过 profile 映射能同时处理中文表头、别名和代码命名。

## AI Skill

[skills/table-codegen/SKILL.md](skills/table-codegen/SKILL.md) 是中文 Codex Skill 源码。它指导 AI 接入新表格、修改 profile/模板、运行生成器，并依据“表格、profile、模板”三层定位问题。
