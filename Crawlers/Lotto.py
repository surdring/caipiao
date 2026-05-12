"""
大乐透开奖数据爬虫 - 补充下载模式
只下载数据库中不存在的新数据，不清空历史数据
"""
import requests
import sqlite3
import os
from random import randint, sample
import time

# SQLite 数据库文件路径
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'caipiao.db')


def get_db_connection():
    """获取数据库连接"""
    return sqlite3.connect(DB_PATH)


def get_latest_date(conn):
    """获取数据库中最新的开奖日期"""
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(lotteryDrawTime) FROM lotto")
    result = cursor.fetchone()
    cursor.close()
    if result and result[0]:
        return result[0]
    return None


def pparser(conn=None, force_full=False):
    """
    爬取大乐透历史开奖数据 - 补充下载模式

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
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Referer': 'https://www.lottery.gov.cn/',
    }

    # 先获取第一页，确定总页数
    base_url = 'https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry?gameNo=85&provinceId=0&pageSize=30&isVerify=1&pageNo=1'
    print(f"正在请求第1页...")

    resp = session.get(base_url, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    if not data.get('success'):
        print(f"API返回错误: {data.get('errorMessage')}")
        if should_close:
            conn.close()
        return 0, 0

    pages = data['value']['pages']
    print(f"总页数: {pages}")

    # 处理第一页数据
    inserted_count = parse_and_save(data['value']['list'], conn, latest_date)

    # 处理剩余页（如果是补充模式且第一页没有新数据，则提前终止）
    stop_early = False
    for page_no in range(2, pages + 1):
        if stop_early or (not force_full and latest_date and inserted_count == 0):
            print("检测到没有新数据，提前停止爬取")
            break

        time.sleep(0.5)  # 避免请求过快
        url = f'https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry?gameNo=85&provinceId=0&pageSize=30&isVerify=1&pageNo={page_no}'
        print(f"正在请求第 {page_no}/{pages} 页...")

        resp = session.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        if data.get('success') and data['value'].get('list'):
            page_inserted = parse_and_save(data['value']['list'], conn, latest_date)
            inserted_count += page_inserted
            # 如果这一页没有新数据，说明后面的页更旧，提前终止
            if not force_full and latest_date and page_inserted == 0:
                stop_early = True
        else:
            print(f"第 {page_no} 页数据为空")

    # 获取总记录数
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM lotto")
    total_count = cursor.fetchone()[0]
    cursor.close()

    if should_close:
        conn.close()

    print(f"\n完成！新增记录: {inserted_count}，数据库总记录: {total_count}")
    return inserted_count, total_count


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


def parse_and_save(data_list, conn, latest_date=None):
    """解析并保存数据到数据库

    Args:
        data_list: API返回的数据列表
        conn: 数据库连接
        latest_date: 数据库中最新日期，用于过滤

    Returns:
        int: 新增记录数
    """
    cursor = conn.cursor()
    count = 0

    for item in data_list:
        result = item.get('lotteryDrawResult', '')
        if not result:
            continue
        nums_raw = result.split()
        if len(nums_raw) != 7:
            continue

        draw_num = item.get('lotteryDrawNum', '')
        draw_time = item.get('lotteryDrawTime', '')

        # 补充模式：如果日期小于等于最新日期，跳过
        if latest_date and draw_time <= latest_date:
            continue

        # 标准化号码（补零 + 范围校验：前区1-35，后区1-12）
        red_balls = [_normalize_number(n, max_value=35) for n in nums_raw[:5]]
        blue_balls = [_normalize_number(n, max_value=12) for n in nums_raw[5:]]

        if any(r is None for r in red_balls) or any(b is None for b in blue_balls):
            print(f"号码校验失败，跳过: 期号={draw_num}, result={result}")
            continue

        # 插入数据（忽略重复）
        try:
            cursor.execute(
                "INSERT OR IGNORE INTO lotto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (red_balls[0], red_balls[1], red_balls[2], red_balls[3], red_balls[4],
                 blue_balls[0], blue_balls[1], draw_num, draw_time)
            )
            if cursor.rowcount > 0:
                count += 1
        except sqlite3.IntegrityError:
            pass  # 忽略重复数据

    conn.commit()
    cursor.close()
    print(f"本页新增 {count} 条记录")
    return count


def update_data():
    """
    更新大乐透数据（供外部调用）
    自动初始化数据库（如果不存在），然后补充下载最新数据

    Returns:
        dict: 更新结果 {success, inserted, total, message}
    """
    try:
        init_db()
        conn = get_db_connection()
        inserted, total = pparser(conn, force_full=False)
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
def get_same(data, red_num, blue_num):
    red_one_same = []
    red_two_same = []
    red_three_same = []
    red_four_same = []
    red_five_same = []
    blue_two_same = []
    for d in data:
        red_data = d[0:5]
        blue_data = d[5:]

        red_set = set(red_data)
        blue_set = set(blue_data)
        red_same = red_set & red_num
        blue_same = blue_set & blue_num
        if len(blue_same) == 2:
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
            if len(blue_same) == 2:
                print('BBQ了，中了')
    print(f"红球一个同号有{len(red_one_same)}个")
    print(f"红球两个同号{len(red_two_same)}个")
    print(f"红球三个同号{len(red_three_same)}个")
    print(f"红球四个同号{len(red_four_same)}个，{red_four_same}")
    print(f"红球五个同号{len(red_five_same)}个，{red_five_same}")
    print(f"篮球同号{len(blue_two_same)}个")
    if len(red_five_same) < 1 and len(red_four_same) < 1:
        return red_num, blue_num
    else:
        return False


def random_select(red_last, blue_last):
    """
    随机选择一组号码
    :return: 返回随机选择的这一组号码
    """
    red = {'01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12', '13', '14', '15', '16', '17', '18',
           '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35'}
    blue = {'01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12'}
    red_last_N = red - red_last
    print("red-last", red - red_last_N)
    rand_n = randint(1, 2)
    print(f'rand_n:', rand_n)
    red_part1 = sample(list(red_last_N), 5 - rand_n)
    red_part2 = sample(list(red_last), rand_n)
    red_list = set(red_part1 + red_part2)
    blue_last_n = blue - set(blue_last)
    blue_part1 = sample(list(blue_last_n), 2)
    blue_list = set(blue_part1)
    return red_list, blue_list


def display(*args):
    """按照格式输出大乐透号码"""
    red_list = list(args[0])
    blue = list(args[1])
    red_list.sort(reverse=False)
    blue_list = sorted(blue)
    for i in range(len(red_list)):
        print('{:0>2}'.format(red_list[i]), end=" ")
    print('| ', end="")
    for i in range(len(blue_list)):
        print('{:0>2}'.format(blue_list[i]), end=" ")
    print()


def init_db():
    """初始化SQLite数据库和表

    lotto 表字段说明:
    - lotteryDrawNum: 期号（如 '26041'）
    - lotteryDrawTime: 开奖日期（如 '2026-04-18'，YYYY-MM-DD）
    - UNIQUE(lotteryDrawNum) 约束确保同一期号不重复插入
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 检查表是否已存在且缺少 UNIQUE 约束
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='lotto'")
    row = cursor.fetchone()
    need_migrate = False
    if row and 'UNIQUE' not in row[0]:
        need_migrate = True

    if need_migrate:
        # 迁移：创建带约束的新表 → 复制数据 → 删除旧表 → 重命名
        print('检测到 lotto 表缺少 UNIQUE 约束，正在迁移...')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS lotto_new (
                red_1 TEXT,
                red_2 TEXT,
                red_3 TEXT,
                red_4 TEXT,
                red_5 TEXT,
                blue_1 TEXT,
                blue_2 TEXT,
                lotteryDrawNum TEXT,
                lotteryDrawTime TEXT,
                UNIQUE(lotteryDrawNum)
            )
        ''')
        cursor.execute('INSERT OR IGNORE INTO lotto_new SELECT * FROM lotto')
        cursor.execute('DROP TABLE lotto')
        cursor.execute('ALTER TABLE lotto_new RENAME TO lotto')
        conn.commit()
        print('lotto 表迁移完成，已添加 UNIQUE(lotteryDrawNum) 约束')
    else:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS lotto (
                red_1 TEXT,
                red_2 TEXT,
                red_3 TEXT,
                red_4 TEXT,
                red_5 TEXT,
                blue_1 TEXT,
                blue_2 TEXT,
                lotteryDrawNum TEXT,
                lotteryDrawTime TEXT,
                UNIQUE(lotteryDrawNum)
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

    # 可选：查询并对比号码（默认注释掉）
    # conn = get_db_connection()
    # sl_sql = "SELECT red_1, red_2, red_3, red_4, red_5, blue_1, blue_2 FROM lotto"
    # sql_data = get_sql_data(sl_sql, conn)
    # h = {'08', '10', '14', '24', '05'}
    # b = {'01', '06'}
    # get_same(sql_data, h, b)
    # conn.close()

