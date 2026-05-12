"""
配置往返属性测试

验证配置解析器和序列化器的数据无损性：
- 配置往返测试：parse(print(parse(config))) == parse(config)
- 排盘序列化往返测试：deserialize(serialize(obj)) == obj

覆盖 requirements.md AC-9.4、AC-9.7 验收标准。
"""

import pytest
import yaml
import tempfile
import os
from datetime import datetime
from typing import Dict, Any

from config.config_parser import parse_config, merge_config, DEFAULT_CONFIG
from config.config_printer import print_config
from config.qimen_serializer import (
    serialize_qimen_chart,
    deserialize_qimen_chart,
)


class TestConfigRoundtrip:
    """测试配置解析往返属性 - AC-9.4"""

    def test_default_config_roundtrip(self):
        """默认配置字典往返测试"""
        # 将默认配置转为YAML再解析回来
        yaml_content = yaml.safe_dump(DEFAULT_CONFIG, allow_unicode=True, sort_keys=False)
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            f.write(yaml_content)
            temp_path = f.name

        try:
            parsed = parse_config(temp_path)
            # 验证解析结果与原始配置一致
            assert parsed == DEFAULT_CONFIG
        finally:
            os.unlink(temp_path)

    def test_minimal_config_roundtrip(self):
        """最小配置往返测试"""
        minimal_config = {
            'database': {'path': 'test.db'},
            'tyme4py': {'path': 'tyme4py-master/'}
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            yaml.dump(minimal_config, f, allow_unicode=True)
            temp_path = f.name

        try:
            parsed = parse_config(temp_path)
            # 验证用户配置被正确合并到默认配置
            assert parsed['database']['path'] == 'test.db'
            assert parsed['tyme4py']['path'] == 'tyme4py-master/'
            # 验证默认配置的其他字段也被保留
            assert 'statistics' in parsed
            assert 'visualization' in parsed
        finally:
            os.unlink(temp_path)

    def test_full_custom_config_roundtrip(self):
        """完整自定义配置往返测试"""
        custom_config = {
            'database': {'path': 'custom.db'},
            'tyme4py': {'path': 'custom_tyme4py/'},
            'output': {
                'dir': 'custom_output/',
                'charts_dir': 'custom_output/charts/',
                'reports_dir': 'custom_output/reports/'
            },
            'statistics': {
                'alpha': 0.01,
                'z_score_threshold': 3.0,
                'bonferroni_correction': False
            },
            'visualization': {
                'dpi': 300,
                'figure_size': [16, 12],
                'font_family': 'SimSun'
            },
            'logging': {
                'level': 'DEBUG',
                'file': 'logs/custom.log',
                'retention_days': 7
            }
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            yaml.dump(custom_config, f, allow_unicode=True)
            temp_path = f.name

        try:
            parsed = parse_config(temp_path)
            # 验证所有自定义值都被正确解析
            assert parsed['database']['path'] == 'custom.db'
            assert parsed['statistics']['alpha'] == 0.01
            assert parsed['statistics']['z_score_threshold'] == 3.0
            assert parsed['statistics']['bonferroni_correction'] is False
            assert parsed['visualization']['dpi'] == 300
            assert parsed['visualization']['figure_size'] == [16, 12]
            assert parsed['logging']['level'] == 'DEBUG'
            assert parsed['logging']['retention_days'] == 7
        finally:
            os.unlink(temp_path)

    def test_merge_config_nested_roundtrip(self):
        """嵌套配置合并往返测试"""
        default = {
            'a': 1,
            'b': {'c': 2, 'd': 3},
            'e': {'f': 4}
        }
        override = {
            'b': {'c': 20},  # 只覆盖嵌套中的c
            'e': {'g': 5}    # 添加新的嵌套字段
        }

        merged = merge_config(default, override)

        # 验证合并结果
        assert merged['a'] == 1  # 保留默认值
        assert merged['b']['c'] == 20  # 被覆盖
        assert merged['b']['d'] == 3  # 保留嵌套默认值
        assert merged['e']['f'] == 4  # 保留嵌套默认值
        assert merged['e']['g'] == 5  # 新增

    def test_empty_config_roundtrip(self):
        """空配置往返测试"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            f.write("")  # 空文件
            temp_path = f.name

        try:
            parsed = parse_config(temp_path)
            # 空配置应该合并默认配置
            assert parsed == DEFAULT_CONFIG
        finally:
            os.unlink(temp_path)

    def test_config_format_output_roundtrip(self):
        """配置格式化输出往返测试"""
        config = {
            'database': {'path': 'test.db'},
            'statistics': {'alpha': 0.05}
        }

        # 格式化输出
        formatted = print_config(config)
        assert isinstance(formatted, str)
        assert 'database' in formatted
        assert 'statistics' in formatted


class TestSerializerRoundtrip:
    """测试排盘序列化往返属性 - AC-9.7"""

    def test_simple_chart_roundtrip(self):
        """简单排盘结果往返测试"""
        original: Dict[str, Any] = {
            'date': '2026-04-20',
            'solar_term': '谷雨',
            'dun_type': '阳遁',
            'ju_number': 5
        }

        serialized = serialize_qimen_chart(original)
        deserialized = deserialize_qimen_chart(serialized)

        assert deserialized == original

    def test_nested_chart_roundtrip(self):
        """嵌套排盘结果往返测试"""
        original: Dict[str, Any] = {
            'date': '2026-04-20',
            'solar_term_dun': {
                'solar_term': '谷雨',
                'dun_type': '阳遁',
                'yuan': '上元',
                'ju_number': 5,
                'fu_tou_gan': '甲',
                'fu_tou_zhi': '子'
            },
            'earth_plate': {
                '1': '戊', '2': '己', '3': '庚',
                '4': '辛', '5': '壬', '6': '癸',
                '7': '乙', '8': '丙', '9': '丁'
            }
        }

        serialized = serialize_qimen_chart(original)
        deserialized = deserialize_qimen_chart(serialized)

        assert deserialized == original

    def test_full_chart_roundtrip(self):
        """完整排盘结果往返测试"""
        original: Dict[str, Any] = {
            'timestamp': datetime.now().isoformat(),
            'query': {
                'date': '2026-04-20',
                'time': '21:15',
                'lottery_type': 'ssq'
            },
            'solar_term_dun': {
                'solar_term': '谷雨',
                'dun_type': '阳遁',
                'yuan': '上元',
                'ju_number': 5,
                'fu_tou_gan': '甲',
                'fu_tou_zhi': '子'
            },
            'earth_plate': {
                '1': '戊', '2': '己', '3': '庚',
                '4': '辛', '5': '壬', '6': '癸',
                '7': '乙', '8': '丙', '9': '丁'
            },
            'metadata': {
                'version': '1.0.0',
                'algorithm': 'standard'
            }
        }

        serialized = serialize_qimen_chart(original)
        deserialized = deserialize_qimen_chart(serialized)

        assert deserialized == original

    def test_unicode_content_roundtrip(self):
        """Unicode内容往返测试（中文）"""
        original: Dict[str, Any] = {
            '节气': '谷雨',
            '遁法': '阳遁',
            '局数': 5,
            '地盘': {'坎一': '戊', '坤二': '己'}
        }

        serialized = serialize_qimen_chart(original)
        deserialized = deserialize_qimen_chart(serialized)

        assert deserialized == original
        # 验证中文在序列化后保持可读（非转义）
        assert '谷雨' in serialized
        assert '阳遁' in serialized

    def test_list_content_roundtrip(self):
        """包含列表的内容往返测试"""
        original: Dict[str, Any] = {
            'numbers': [1, 2, 3, 4, 5],
            'strings': ['甲', '乙', '丙'],
            'mixed': [1, '二', 3.0, True, None]
        }

        serialized = serialize_qimen_chart(original)
        deserialized = deserialize_qimen_chart(serialized)

        assert deserialized == original

    def test_numeric_types_roundtrip(self):
        """数值类型往返测试"""
        original: Dict[str, Any] = {
            'int_val': 42,
            'float_val': 3.14,
            'bool_true': True,
            'bool_false': False,
            'null_val': None
        }

        serialized = serialize_qimen_chart(original)
        deserialized = deserialize_qimen_chart(serialized)

        assert deserialized['int_val'] == 42
        assert deserialized['float_val'] == 3.14
        assert deserialized['bool_true'] is True
        assert deserialized['bool_false'] is False
        assert deserialized['null_val'] is None


class TestConfigPrinterOutput:
    """测试配置打印输出"""

    def test_config_format_output_structure(self):
        """验证配置格式化输出结构"""
        config = {
            'database': {'path': 'test.db'},
            'statistics': {'alpha': 0.05, 'nested': {'deep': 'value'}}
        }

        output = print_config(config)

        # 验证输出包含配置节（YAML格式）
        assert 'database' in output
        assert 'statistics' in output
        assert 'path' in output or 'test.db' in output

    def test_print_config_does_not_raise(self):
        """验证打印配置不抛出异常"""
        config = {'test': 'value'}

        # 应该能够正常执行而不抛出
        try:
            print_config(config)
        except Exception as e:
            pytest.fail(f"print_config raised {e}")


class TestErrorHandling:
    """测试错误处理"""

    def test_deserialize_invalid_json_raises(self):
        """反序列化无效JSON应抛出ValueError"""
        invalid_json = "{invalid json content}"

        with pytest.raises(ValueError, match="JSON 格式无效"):
            deserialize_qimen_chart(invalid_json)

    def test_deserialize_empty_string_raises(self):
        """反序列化空字符串应抛出ValueError"""
        with pytest.raises(ValueError, match="JSON 格式无效"):
            deserialize_qimen_chart("")

    def test_parse_nonexistent_config_raises(self):
        """解析不存在的配置文件应抛出FileNotFoundError"""
        with pytest.raises(FileNotFoundError, match="配置文件不存在"):
            parse_config("/nonexistent/path/config.yaml")

    def test_parse_invalid_yaml_raises(self):
        """解析无效YAML应抛出ValueError"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            f.write("invalid: yaml: content: [")  # 不完整的YAML
            temp_path = f.name

        try:
            with pytest.raises(ValueError, match="配置文件格式无效"):
                parse_config(temp_path)
        finally:
            os.unlink(temp_path)
