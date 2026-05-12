"""pytest 全局配置"""

import pytest


def pytest_configure(config):
    """注册自定义 mark"""
    config.addinivalue_line("markers", "integration: 真实数据库集成测试（需 caipiao.db 存在）")
    config.addinivalue_line("markers", "slow: 标记耗时较长的测试（如端到端集成测试、性能测试）")
    config.addinivalue_line("markers", "flaky: 随机波动可能导致偶发失败，建议配置 reruns")


@pytest.fixture(autouse=True)
def _reset_mapping_cache():
    """每个测试前重置 mapping 模块的模块级缓存，避免测试间耦合"""
    from analysis.mapping import _reset_cache
    _reset_cache()
    yield
