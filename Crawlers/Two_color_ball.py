"""
双色球开奖数据爬虫 - 补充下载模式
只下载数据库中不存在的新数据，不清空历史数据

数据源:
  - 补充下载: 中国福彩网官方 API (cwl.gov.cn) — 最新约 2000 期
  - 全量下载: 500.com 历史数据接口 — 全部 3400+ 期
"""
import requests
import json
import sqlite3
import os
import re
import time
from datetime import datetime
from bs4 import BeautifulSoup
from collections import Counter
from random import randrange, randint, sample
import random

# SQLite 数据库文件路径
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'caipiao.db')


def get_db_connection():
    """获取数据库连接"""
    return sqlite3.connect(DB_PATH)


def get_latest_date(conn):
    """获取数据库中最新的开奖日期

    注意: ssq 表 no 字段实际存储日期（如 '2026-04-19'），
    date 字段实际存储期号（如 '2026043'），因此查询 MAX(no)。
    全量下载后更早记录的 no 字段可能暂存期号格式，需过滤。
    """
    cursor = conn.cursor()
    # 过滤期号格式，只保留 YYYY-MM-DD 格式的日期记录
    cursor.execute("SELECT MAX(no) FROM ssq WHERE no LIKE '____-__-__'")
    result = cursor.fetchone()
    cursor.close()
    if result and result[0]:
        return result[0]
    return None


def date_str_to_datetime(date_str):
    """将日期字符串转换为datetime对象（支持多种格式）"""
    for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y年%m月%d日']:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    return None


def _normalize_number(num_str: str, max_value: int = 0) -> str:
    """将号码标准化为两位数字符串，并校验范围

    Args:
        num_str: 原始号码字符串（如 '2', '02', '14'）
        max_value: 最大合法值（0 表示不校验范围）

    Returns:
        标准化后的两位数字符串，校验失败返回 None
    """
    try:
        num = int(num_str.strip())
    except (ValueError, AttributeError):
        return None
    if max_value and (num < 1 or num > max_value):
        return None
    return f'{num:02d}'


def _parse_cwl_date(date_str: str) -> str:
    """解析中国福彩网 API 返回的日期格式

    输入格式: '2026-04-21(二)' 或 '2026-04-21'
    输出格式: '2026-04-21'
    """
    match = re.match(r'(\d{4}-\d{2}-\d{2})', date_str)
    return match.group(1) if match else date_str[:10]


# 中国福彩网官方 API（补充下载）
_CWL_API_URL = 'https://www.cwl.gov.cn/cwl_admin/front/cwlkj/search/kjxx/findDrawNotice'
_CWL_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/javascript, */*; q=0.01',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Referer': 'https://www.cwl.gov.cn/kjxx/ssq/',
    'X-Requested-With': 'XMLHttpRequest',
}

# 500.com 历史数据接口（全量下载）
_500COM_API_URL = 'https://datachart.500.com/ssq/history/newinc/history.php'
_SSQ_FIRST_ISSUE = '03001'  # 双色球首发期号（2003年）
_500COM_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Referer': 'https://datachart.500.com/ssq/',
}


def _fetch_full_from_500com(session, cursor) -> tuple:
    """从 500.com 获取全部历史开奖数据（3400+ 期）

    500.com 支持按期号范围查询，可获取从首发期至今的全部数据。
    返回 HTML 表格，需用 BeautifulSoup 解析。

    Args:
        session: requests.Session 对象
        cursor: 数据库游标

    Returns:
        (新增记录数, 日期补充数) 元组
    """
    # 获取最新期号：先从 CWL API 获取最新一期
    latest_code = '26099'  # 默认上限
    try:
        resp = session.get(_CWL_API_URL, params={'name': 'ssq', 'issueCount': 1}, timeout=15)
        data = resp.json()
        results = data.get('result', [])
        if results:
            latest_code = results[0].get('code', '26099')
    except Exception:
        pass

    # 500.com 期号格式: 03001（5位），CWL 格式: 2003001（7位）
    # 转换: 取后5位作为 500.com 格式
    end_code_500 = latest_code[-5:] if len(latest_code) > 5 else latest_code
    params = {'start': _SSQ_FIRST_ISSUE, 'end': end_code_500}

    print(f"从 500.com 获取全量数据（{_SSQ_FIRST_ISSUE} ~ {end_code_500}）...")
    try:
        resp = session.get(_500COM_API_URL, params=params, headers=_500COM_HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        print(f"请求 500.com 失败: {e}")
        return 0, 0

    soup = BeautifulSoup(resp.text, 'html.parser')
    trs = soup.find_all('tr', class_='t_tr1')
    print(f"获取到 {len(trs)} 期数据")

    inserted_count = 0
    for tr in trs:
        tds = tr.find_all('td')
        if len(tds) < 8:
            continue

        # 500.com 格式: td[0]=期号(5位), td[1-6]=红球, td[7]=蓝球
        code_500 = tds[0].get_text(strip=True)
        red_balls_raw = [tds[i].get_text(strip=True) for i in range(1, 7)]
        blue_raw = tds[7].get_text(strip=True)

        # 标准化号码
        red_balls = [_normalize_number(r, max_value=33) for r in red_balls_raw]
        blue = _normalize_number(blue_raw, max_value=16)

        if any(r is None for r in red_balls) or blue is None:
            print(f"号码校验失败，跳过: 期号={code_500}")
            continue

        # 500.com 期号转 CWL 格式: 03001 → 2003001, 26044 → 2026044
        # 双色球 2003 年首发，所有期号前缀 '20' 即可
        if len(code_500) == 5:
            code_cwl = '20' + code_500
        else:
            code_cwl = code_500

        # 日期: 500.com 无日期字段，暂用期号作为 no 临时值（满足 UNIQUE(no) 约束）
        # 后续由 CWL API 补充更新为真实日期
        draw_date = code_cwl

        # 全量模式: 先删除同一期号的已有记录（避免CWL记录的no=日期与500.com的no=期号产生重复）
        cursor.execute("DELETE FROM ssq WHERE date = ?", (code_cwl,))
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (red_balls[0], red_balls[1], red_balls[2],
             red_balls[3], red_balls[4], red_balls[5],
             blue, draw_date, code_cwl)
        )
        inserted_count += 1

    print(f"500.com 全量下载完成，新增 {inserted_count} 条")

    # 用 CWL API 补充最新约 2000 期的日期字段（500.com 无日期）
    # 500.com 插入时 no 字段暂存期号，此处更新为真实日期
    print("从 CWL API 补充日期信息...")
    updated = 0
    unmatched_count = 0
    conflict_count = 0
    try:
        resp = session.get(_CWL_API_URL, params={'name': 'ssq', 'issueCount': 9999}, timeout=30)
        data = resp.json()
        cwl_results = data.get('result', [])
        for item in cwl_results:
            code = item.get('code', '')
            draw_date = _parse_cwl_date(item.get('date', ''))
            if code and draw_date:
                try:
                    # no 字段暂存期号，匹配后更新为日期
                    cursor.execute(
                        "UPDATE ssq SET no = ? WHERE date = ? AND no = ?",
                        (draw_date, code, code)
                    )
                    if cursor.rowcount > 0:
                        updated += 1
                    else:
                        unmatched_count += 1
                except sqlite3.IntegrityError:
                    # 同一日期已被其他记录占用（UNIQUE(no)冲突），跳过
                    conflict_count += 1
                    continue
        print(f"补充日期信息 {updated} 条，未匹配 {unmatched_count} 条，冲突跳过 {conflict_count} 条")
    except Exception as e:
        print(f"补充日期信息整体失败: {e}")

    return inserted_count, updated


def pparser(conn=None, force_full=False):
    """
    爬取双色球历史开奖数据

    数据源:
      - 补充下载: 中国福彩网官方 API (cwl.gov.cn) — 最近 50 期，含完整日期
      - 全量下载: 500.com 历史数据 (3400+ 期) + CWL API 补充日期（最新约 2000 期）

    Args:
        conn: 数据库连接对象，为None时自动创建
        force_full: 是否强制全量下载（默认False，只下载新数据）

    Returns:
        tuple: (新增记录数, 总记录数)
    """
    should_close = False
    if conn is None:
        conn = get_db_connection()
        should_close = True

    # 获取最新日期，用于过滤已存在的数据
    latest_date = None if force_full else get_latest_date(conn)
    print(f"数据库最新日期: {latest_date if latest_date else '无数据'}")

    session = requests.Session()
    session.headers.update(_CWL_HEADERS)

    inserted_count = 0
    cursor = conn.cursor()

    if force_full:
        # 全量下载：使用 500.com 历史数据接口（覆盖全部 3400+ 期）
        # CWL API 上限仅约 2000 期，无法获取完整历史
        inserted_count, date_updated = _fetch_full_from_500com(session, cursor)
        conn.commit()
        print(f"全量下载完成: 新增 {inserted_count} 条，日期补充 {date_updated} 条")
    else:
        # 补充下载：只获取最近 50 期，筛选新数据
        params = {'name': 'ssq', 'issueCount': 50}
        try:
            resp = session.get(_CWL_API_URL, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"请求福彩网 API 失败: {e}")
            if should_close:
                conn.close()
            return 0, 0

        if data.get('state') != 0:
            print(f"API 返回错误: {data.get('message', '未知')}")
            if should_close:
                conn.close()
            return 0, 0

        results = data.get('result', [])
        print(f"获取到 {len(results)} 期数据")

        for item in results:
            draw_date = _parse_cwl_date(item.get('date', ''))

            # 补充模式：遇到已存在的日期则停止
            if latest_date and draw_date <= latest_date:
                print(f"遇到已有数据日期 {draw_date}，停止爬取")
                break

            _insert_ssq_record(cursor, item)
            if cursor.rowcount > 0:
                inserted_count += 1

        conn.commit()

    # 获取总记录数
    cursor.execute("SELECT COUNT(*) FROM ssq")
    total_count = cursor.fetchone()[0]
    cursor.close()

    if should_close:
        conn.close()

    print(f"\n完成！新增记录: {inserted_count}，数据库总记录: {total_count}")
    return inserted_count, total_count


def _insert_ssq_record(cursor, item: dict) -> None:
    """解析单条福彩网 API 记录并插入数据库

    API 字段: code(期号), date(日期如'2026-04-21(二)'), red(红球如'02,14,17,18,22,30'), blue(蓝球如'01')
    数据库字段: red_1~red_6, blue, no(日期), date(期号) — 注意 no/date 互换
    """
    code = item.get('code', '')
    date_raw = item.get('date', '')
    red_str = item.get('red', '')
    blue_raw = item.get('blue', '')

    draw_date = _parse_cwl_date(date_raw)
    red_raw_list = red_str.split(',') if red_str else []

    if len(red_raw_list) != 6 or not blue_raw or not draw_date or not code:
        return

    # 标准化号码（补零 + 范围校验：红球1-33，蓝球1-16）
    red_balls = [_normalize_number(r, max_value=33) for r in red_raw_list]
    blue = _normalize_number(blue_raw, max_value=16)

    if any(r is None for r in red_balls) or blue is None:
        print(f"号码校验失败，跳过: 期号={code}, red={red_str}, blue={blue_raw}")
        return

    try:
        cursor.execute(
            "INSERT OR IGNORE INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (red_balls[0], red_balls[1], red_balls[2],
             red_balls[3], red_balls[4], red_balls[5],
             blue, draw_date, code)
        )
    except sqlite3.IntegrityError:
        pass


def update_data(force_full=False):
    """
    更新双色球数据（供外部调用）
    自动初始化数据库（如果不存在），然后补充下载最新数据

    Args:
        force_full: 是否全量下载（默认False，仅补充最新数据）。
                    True时调用500.com历史接口获取全部3400+期。

    Returns:
        dict: 更新结果 {success, inserted, total, message}
    """
    try:
        init_db()
        conn = get_db_connection()
        inserted, total = pparser(conn, force_full=force_full)
        conn.close()
        return {
            'success': True,
            'inserted': inserted,
            'total': total,
            'message': f'成功新增 {inserted} 条记录，数据库共 {total} 条'
        }
    except Exception as e:
        return {
            'success': False,
            'inserted': 0,
            'total': 0,
            'message': f'更新失败: {str(e)}'
        }


# ============================================================
# DEPRECATED: 以下函数为原始爬虫脚本的遗留功能，与当前系统无关，请勿使用
# ============================================================

def predict(red_num, blue_num):
    red_count = Counter(red_num)
    blue_count = Counter(blue_num)

    print('------------------------------------------------------------------------------')
    # 按照出现频率倒序
    red_sorted = sorted(red_count.items(), key=lambda x: x[1], reverse=True)
    blue_sorted = sorted(blue_count.items(), key=lambda x: x[1], reverse=True)
    red = red_sorted[0:6]
    blue = blue_sorted[0:3]

    red = list(map(lambda x: x[0], red))
    blue = list(map(lambda x: x[0], blue))
    red.sort()
    blue.sort()
    print('号码低频-1注：' + str(red) + ' | ' + blue[0])
    print('号码低频-2注：' + str(red) + ' | ' + blue[1])
    print('号码低频-3注：' + str(red) + ' | ' + blue[2])
    print('------------------------------------------------------------------------------')
    # 按照出现频率顺序
    red_sorted = sorted(red_count.items(), key=lambda x: x[1], reverse=False)
    blue_sorted = sorted(blue_count.items(), key=lambda x: x[1], reverse=False)
    red = red_sorted[0:6]
    blue = blue_sorted[0:3]

    red = list(map(lambda x: x[0], red))
    blue = list(map(lambda x: x[0], blue))
    red.sort()
    blue.sort()
    print('号码高频-1注：' + str(red) + ' | ' + blue[0])
    print('号码高频-2注：' + str(red) + ' | ' + blue[1])
    print('号码高频-3注：' + str(red) + ' | ' + blue[2])


# 从数据库中获取中奖号
def get_sql_data(sql, conn=None):
    """执行SQL查询并返回结果"""
    should_close = False
    if conn is None:
        conn = get_db_connection()
        should_close = True

    cursor = conn.cursor()
    cursor.execute(sql)
    db_data = cursor.fetchall()
    cursor.close()

    if should_close:
        conn.close()
    return db_data


# 把选号和往期中奖号码对比，用集合交集运算取相同号
def get_same(data, red, blue):
    red_one_same = []
    red_two_same = []
    red_three_same = []
    red_four_same = []
    red_five_same = []
    red_six_same = []
    blue_two_same = []
    for d in data:
        red_data = d[0:6]
        blue_data = d[6:]
        # print(f"blue_data:{blue_data}")

        red_set = set(red_data)
        blue_set = set(blue_data)
        # print(f"blue_set:{blue_set}")
        red_same = red_set & red
        blue_same = blue_set & blue
        if len(blue_same) > 0:
            blue_two_same.append(d)
        if len(red_same) == 1:
            red_one_same.append(d)
        elif len(red_same) == 2:
            red_two_same.append(d)
        elif len(red_same) == 3:
            red_three_same.append(d)
        elif len(red_same) == 4:
            red_four_same.append(d)
        elif len(red_same) == 5:
            red_five_same.append(d)
        elif len(red_same) == 6:
            red_six_same.append(d)
        elif len(red_same) == 6 and len(blue_same) > 0:
            print('BBQ了，中了')
    # print(f"红球一个同号有{len(red_one_same)}个，{red_one_same}")
    print(f"红球一个同号有{len(red_one_same)}个")
    # print(f"红球两个同号{len(red_two_same)}个，{red_two_same}")
    print(f"红球两个同号{len(red_two_same)}个")
    # print(f"红球三个同号{len(red_three_same)}个，{red_three_same}")
    print(f"红球三个同号{len(red_three_same)}个")
    # print(f"红球四个同号{len(red_four_same)}个，{red_four_same}")
    print(f"红球四个同号{len(red_four_same)}个")
    print(f"红球五个同号{len(red_five_same)}个，{red_five_same}")

    print(f"不可思议的红球六个同号{len(red_six_same)}个，{red_six_same}")
    # print(f"篮球同号{len(blue_two_same)}个")
    # 当同号数少于5时返回号码
    if len(red_five_same) < 1 and len(red_six_same) < 1:
        return red, blue
    else:
        return False


def random_select(last):
    """
    随机选择一组号码
    :return: 返回随机选择的这一组号码，如[9,12,16,20,30,33 3]
    """
    # *************begin************#

    red = {'01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12', '13', '14', '15', '16', '17', '18',
           '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33'}
    blue = {'01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12', '13', '14', '15', '16'}
    # last_n = set(last)
    red_last = red-last
    print("red-last", red-last)
    rand_n = randint(1, 2)
    print(f'rand_n:', rand_n)
    red_part1 = sample(list(red_last), 6-rand_n)
    red_part2 = sample(list(last), rand_n)
    red_list = set(red_part1 + red_part2)
    # print('red_list', red_list)
    blue_list = set(sample(list(blue), 1))
    # print('blue_list', blue_list)
    return red_list, blue_list


def display(*args):
    """
    #     按照题目所要求格式输出列表中的双色球号码
    #     :param balls:双色球号码如[9,12,16,20,30,33 3]
    #     :print:输出格式为09 12 16 20 30 33 | 03
    #     :return: 无返回值
    """
    red_list = list(args[0])
    blue = list(args[1])
    red_list.sort(reverse=False)
    for i in range(len(red_list)):
        print('{:0>2}'.format(red_list[i]), end=" ")
    print('| {:0>2} '.format(blue[0]))


# random.seed(3)

def init_db():
    """初始化SQLite数据库和表

    ssq 表字段说明（历史数据互换问题）:
    - no 字段实际存储开奖日期（如 '2026-04-19'）
    - date 字段实际存储期号（如 '2026043'）
    - UNIQUE(no) 约束确保同一日期不重复插入
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 检查表是否已存在且缺少 UNIQUE 约束
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='ssq'")
    row = cursor.fetchone()
    need_migrate = False
    if row and 'UNIQUE' not in row[0]:
        need_migrate = True

    if need_migrate:
        # 迁移：创建带约束的新表 → 复制数据 → 删除旧表 → 重命名
        print('检测到 ssq 表缺少 UNIQUE 约束，正在迁移...')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ssq_new (
                red_1 TEXT,
                red_2 TEXT,
                red_3 TEXT,
                red_4 TEXT,
                red_5 TEXT,
                red_6 TEXT,
                blue TEXT,
                no TEXT,
                date TEXT,
                UNIQUE(no)
            )
        ''')
        cursor.execute('INSERT OR IGNORE INTO ssq_new SELECT * FROM ssq')
        cursor.execute('DROP TABLE ssq')
        cursor.execute('ALTER TABLE ssq_new RENAME TO ssq')
        conn.commit()
        print('ssq 表迁移完成，已添加 UNIQUE(no) 约束')
    else:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ssq (
                red_1 TEXT,
                red_2 TEXT,
                red_3 TEXT,
                red_4 TEXT,
                red_5 TEXT,
                red_6 TEXT,
                blue TEXT,
                no TEXT,
                date TEXT,
                UNIQUE(no)
            )
        ''')
        conn.commit()

    conn.close()


if __name__ == '__main__':
    # 初始化数据库
    init_db()

    # 更新数据（补充下载模式）
    result = update_data()
    print(result['message'])

    # 可选：分析数据并预测（默认注释掉）
    # conn = get_db_connection()
    # sl_sql = "SELECT red_1, red_2, red_3, red_4, red_5, red_6, blue, no FROM ssq ORDER BY no DESC"
    # sql_data = get_sql_data(sl_sql, conn)
    # ls = ('03', '05', '08', '13', '15', '28')
    # get_same(sql_data, set(ls), set("5"))
    # conn.close()

