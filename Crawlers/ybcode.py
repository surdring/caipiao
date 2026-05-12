# 爬取大乐透中奖号码
import json

import requests
from jsonpath import jsonpath
import _mssql

# from base.base_json_data import Crawler
import pymssql
from random import randrange, randint, sample
import random



class YbCode():
    def __init__(self, pages, ve):
        # super().__init__(url, headers)
        self.url = 'https://code.nhsa.gov.cn/yp/getPublishGoodsDataInfo.html'
        self.headers = {
        "User-Agent": 'MQQBrowser/26 Mozilla/5.0 (Linux; U; Android 2.3.7; zh-cn; MB200 Build/GRJ22; CyanogenMod-7) AppleWebKit/533.1 (KHTML, like Gecko) Version/4.0 Mobile Safari/533.1'
    }
        self.post_data = {
            'batchNumber': ve,
            '_search': 'false',
            'nd': '1640137093217',
            'rows': '100',
            'page': pages,
            'sidx': 't.goods_code',
            'sord': 'asc'
        }

    # 获取数据
    def get_yb_data(self):
        response = requests.post(self.url, headers=self.headers, data=self.post_data)
        return response.content

    # 保存号码到数据库
    def parse_data_sql(self, data, ve):
        if data:
            # cursor = self.connect.cursor()
            dict_data = json.loads(data)
            rows = jsonpath(dict_data, '$..rows[*]')
            # print(rows)
            for i in rows:
                rows_list.append((i.get('goodscode', ''), i.get('approvalcode', ''), i.get('goodsstandardcode', ''), i.get('unit', ''), i.get('registeredmedicinemodel', ''),i.get('registeredproductname', '').replace("'", "''"), i.get('goodsname', ''),i.get('registeredoutlook', ''),
                     str(i.get('factor', '')), i.get("companynamesc", '').replace("'", "''"), i.get('minunit', ''), i.get('productcode', ''),i.get('productmedicinemodel', ''), i.get('productinsurancetype', ''), i.get('productname', ''), f"{ve}"))

            # print(rows_list)
            # for d in data:
            #     ldr = d.get("lotteryDrawResult").split(" ")
            #     ldn = d.get("lotteryDrawNum")
            #     ldt = d.get("lotteryDrawTime")
            #     sql = f"insert into Lotto values('{ldr[0]}', '{ldr[1]}', '{ldr[2]}', '{ldr[3]}', '{ldr[4]}', '{ldr[5]}'," \
            #           f" '{ldr[6]}', '{ldn}', '{ldt}')"
            #     cursor.execute(sql)
            #     self.connect.commit()
            # cursor.close()

    def run(self, ve):
        # url
        # headers
        # post——data
        # 发送请求
        data = self.get_yb_data()
        # 解析
        self.parse_data_sql(data, ve)


if __name__ == '__main__':
    yb_url = 'https://code.nhsa.gov.cn/yp/getPublishGoodsDataInfo.html'
    conn = _mssql.connect('127.0.0.1:3350', 'sa', 'xtd@88188335', 'ybcode')
    re = '20220429'
    rows_list = []
    insertStr = "Select "
    for p in range(1, 11):
        # rows_list = []
        yb = YbCode(p, re)
        yb.run(re)
    print(len(rows_list))
    for j in range(len(rows_list)):
        # print(rows_list[j])
        insertRowStr = ','.join(rows_list[j])
        if j == 0:
            insertStr += insertRowStr
        else:
            insertStr += "\n union all \nSelect " + insertRowStr
    # conn.execute_non_query(insertStr)
    # print(insertStr)
    a = conn.execute_query(insertStr)
    print(a)

