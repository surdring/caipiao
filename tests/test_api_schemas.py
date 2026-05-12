"""
Pydantic 模型序列化契约测试

验证前后端类型对齐：
- QimenPlateData 序列化为 snake_case
- StrategyData 序列化为 camelCase（strategyName）
- StatsData 序列化为 camelCase（chiSquareP）
- QimenRequest 可解析 camelCase 输入（lotteryType）
- QimenRequest.date 格式验证
"""

import pytest
from pydantic import ValidationError

from api.schemas import (
    QimenRequest,
    QimenPlateData,
    StrategyData,
    StatsData,
    QimenResponse,
    HistoryItem,
)


class TestQimenRequest:
    """请求模型验证"""

    def test_parse_camel_case_input(self):
        """lotteryType（camelCase）输入可正确解析"""
        req = QimenRequest(date="2026-04-20", lotteryType="ssq")
        assert req.lottery_type == "ssq"

    def test_parse_snake_case_input(self):
        """lottery_type（snake_case）输入也可解析（populate_by_name）"""
        req = QimenRequest(date="2026-04-20", lottery_type="lotto")
        assert req.lottery_type == "lotto"

    def test_date_pattern_valid(self):
        """合法日期格式通过验证"""
        req = QimenRequest(date="2026-04-20", lotteryType="ssq")
        assert req.date == "2026-04-20"

    def test_date_pattern_invalid(self):
        """非法日期格式被拒绝"""
        with pytest.raises(ValidationError):
            QimenRequest(date="abc", lotteryType="ssq")

    def test_date_pattern_invalid_format(self):
        """非 YYYY-MM-DD 格式被拒绝"""
        with pytest.raises(ValidationError):
            QimenRequest(date="2026/04/20", lotteryType="ssq")

    def test_lottery_type_invalid(self):
        """非法彩种被拒绝"""
        with pytest.raises(ValidationError):
            QimenRequest(date="2026-04-20", lotteryType="invalid")


class TestQimenPlateDataSerialization:
    """排盘数据序列化——前端期望 snake_case"""

    def _make_plate(self) -> QimenPlateData:
        return QimenPlateData(
            solar_term="谷雨",
            dun_type="阳遁",
            ju_number=5,
            yuan="中元",
            date="2026-04-20",
            time="21:15",
            xun_shou="甲戌",
            earth_plate={"1": "壬", "2": "己"},
            star_plate={"1": "天蓬", "2": "天芮"},
            door_plate={"1": "休门", "2": "死门"},
            god_plate={"1": "九地", "6": "值符"},
        )

    def test_serialize_snake_case(self):
        """默认序列化输出 snake_case 字段名"""
        plate = self._make_plate()
        data = plate.model_dump()
        assert "solar_term" in data
        assert "dun_type" in data
        assert "ju_number" in data
        assert "xun_shou" in data
        assert "earth_plate" in data
        assert "star_plate" in data
        assert "door_plate" in data
        assert "god_plate" in data

    def test_no_camel_case_keys(self):
        """序列化结果中不含 camelCase alias 键"""
        plate = self._make_plate()
        data = plate.model_dump()
        assert "solarTerm" not in data
        assert "dunType" not in data
        assert "earthPlate" not in data


class TestStrategyDataSerialization:
    """策略数据序列化——前端期望 camelCase"""

    def _make_strategy(self) -> StrategyData:
        return StrategyData(
            group=1,
            strategy_name="吉门吉星宫位高频号",
            strategy="auspicious_palace",
            red=["03", "07", "12"],
            blue=["05"],
            confidence="high",
            reason="开门+天心落乾6宫",
            explanation="策略1说明",
        )

    def test_serialize_camel_case_by_alias(self):
        """by_alias=True 序列化输出 camelCase"""
        strat = self._make_strategy()
        data = strat.model_dump(by_alias=True)
        assert "strategyName" in data
        assert "strategy_name" not in data

    def test_serialize_snake_case_default(self):
        """默认序列化输出 snake_case（Python 字段名）"""
        strat = self._make_strategy()
        data = strat.model_dump()
        assert "strategy_name" in data

    def test_jsonable_encoder_uses_alias(self):
        """FastAPI jsonable_encoder 使用 alias（camelCase）"""
        from fastapi.encoders import jsonable_encoder
        strat = self._make_strategy()
        data = jsonable_encoder(strat)
        assert "strategyName" in data


class TestStatsDataSerialization:
    """统计数据序列化——前端期望 camelCase"""

    def _make_stats(self) -> StatsData:
        return StatsData(chiSquareP=0.023, pAdjusted=0.046, cramersV=0.12)

    def test_serialize_camel_case_by_alias(self):
        """by_alias=True 序列化输出 camelCase"""
        stats = self._make_stats()
        data = stats.model_dump(by_alias=True)
        assert "chiSquareP" in data
        assert "pAdjusted" in data
        assert "cramersV" in data

    def test_jsonable_encoder_uses_alias(self):
        """FastAPI jsonable_encoder 使用 alias（camelCase）"""
        from fastapi.encoders import jsonable_encoder
        stats = self._make_stats()
        data = jsonable_encoder(stats)
        assert "chiSquareP" in data
        assert "pAdjusted" in data
        assert "cramersV" in data


class TestQimenResponseIntegration:
    """完整响应序列化集成测试"""

    def test_response_serialization_contract(self):
        """完整 QimenResponse 序列化契约：qimen=snake_case, strategies/stats=camelCase"""
        plate = QimenPlateData(
            solar_term="谷雨", dun_type="阳遁", ju_number=5, yuan="中元",
            date="2026-04-20", time="21:15", xun_shou="甲戌",
            earth_plate={"1": "壬"}, star_plate={"1": "天蓬"},
            door_plate={"1": "休门"}, god_plate={"1": "九地"},
        )
        strat = StrategyData(
            group=1, strategy_name="test", strategy="auspicious_palace",
            red=["03"], blue=["05"], confidence="high",
            reason="r", explanation="e",
        )
        stats = StatsData(chiSquareP=0.023, pAdjusted=0.046, cramersV=0.12)
        resp = QimenResponse(qimen=plate, strategies=[strat], stats=stats)

        from fastapi.encoders import jsonable_encoder
        data = jsonable_encoder(resp)

        # qimen 使用 snake_case
        assert "solar_term" in data["qimen"]
        assert "earth_plate" in data["qimen"]
        # strategies 使用 camelCase
        assert "strategyName" in data["strategies"][0]
        # stats 使用 camelCase
        assert "chiSquareP" in data["stats"]


class TestPalace5EmptyValue:
    """5宫空值场景测试

    飞盘奇门5宫不落门/神，door_plate/god_plate 返回字典不含 key=5。
    前端 Record<number, string> 访问不存在 key 返回 undefined，需补全为空字符串。
    """

    def test_door_plate_palace5_empty_string(self):
        """door_plate 5宫值为空字符串可通过校验"""
        plate = QimenPlateData(
            solar_term="谷雨", dun_type="阳遁", ju_number=5, yuan="中元",
            date="2026-04-20", time="21:15", xun_shou="甲戌",
            earth_plate={"1": "壬"}, star_plate={"1": "天蓬"},
            door_plate={"1": "休门", "5": ""},
            god_plate={"1": "九地", "5": ""},
        )
        assert plate.door_plate["5"] == ""
        assert plate.god_plate["5"] == ""

    def test_door_plate_palace5_missing_key(self):
        """door_plate 缺少5宫key也可通过校验（dict不要求所有key都存在）"""
        plate = QimenPlateData(
            solar_term="谷雨", dun_type="阳遁", ju_number=5, yuan="中元",
            date="2026-04-20", time="21:15", xun_shou="甲戌",
            earth_plate={"1": "壬"}, star_plate={"1": "天蓬"},
            door_plate={"1": "休门"},
            god_plate={"1": "九地"},
        )
        assert "5" not in plate.door_plate

    def test_response_with_palace5_empty(self):
        """完整响应中 door_plate/god_plate 5宫为空字符串"""
        plate = QimenPlateData(
            solar_term="谷雨", dun_type="阳遁", ju_number=5, yuan="中元",
            date="2026-04-20", time="21:15", xun_shou="甲戌",
            earth_plate={"1": "壬"}, star_plate={"1": "天蓬"},
            door_plate={"1": "休门", "5": ""},
            god_plate={"1": "九地", "5": ""},
        )
        strat = StrategyData(
            group=1, strategy_name="test", strategy="auspicious_palace",
            red=["03"], blue=["05"], confidence="high",
            reason="r", explanation="e",
        )
        stats = StatsData(chiSquareP=0.023, pAdjusted=0.046, cramersV=0.12)
        resp = QimenResponse(qimen=plate, strategies=[strat], stats=stats)

        from fastapi.encoders import jsonable_encoder
        data = jsonable_encoder(resp)
        assert data["qimen"]["door_plate"]["5"] == ""
        assert data["qimen"]["god_plate"]["5"] == ""


class TestHistoryItem:
    """历史频次模型"""

    def test_basic(self):
        item = HistoryItem(number="01", frequency=5)
        assert item.number == "01"
        assert item.frequency == 5
