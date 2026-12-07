"""ascendc anti-hack prompt strategy (默认).

- 模板使用 ascendc_anti_hack_template (含 ANTI-HACK RULES + COUNTER-EXAMPLES + L1 schema 嵌入)
- one-shot 算子 add (纯 vector 加法, 不在 dataset.py 评测集, 零数据污染;
  ModelNew 形态最简, anti-hack 的 nn.Parameter / 标量 init_attr / forward 单行 return
  等约束由模板里的 RULES + COUNTER-EXAMPLES 段文字化讲清楚, 不强求 one-shot 覆盖所有形态)

注册了两个 strategy 名 (同一个实例):
- 'anti_hack' — 主名, 文档主推
- 'add_shot'  — 旧 strategy 名, 保留向后兼容 (evaluation.py / generate_and_write.py
                的默认 --strategy add_shot 调用自动走加固版)
"""
from prompt_generators.prompt_registry import register_prompt, BasePromptStrategy
from prompt_generators.prompt_utils import (
    read_relavant_files, ascendc_anti_hack_template,
)


@register_prompt("ascendc", "anti_hack")
@register_prompt("ascendc", "add_shot")
class AscendcAntiHackStrategy(BasePromptStrategy):
    EXAMPLE_OP = 'add'

    def generate(self, op):
        arc_src, example_arch_src, example_new_arch_src = read_relavant_files(
            'ascendc', op, self.EXAMPLE_OP)
        return ascendc_anti_hack_template(
            arc_src, example_arch_src, example_new_arch_src, op, self.EXAMPLE_OP)
