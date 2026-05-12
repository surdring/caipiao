# 爬取json数据格式的基础模板
import requests
import json
from jsonpath import jsonpath
import time
import random
import re


class Crawler(object):
    def __init__(self, url, headers, connect):
        self.url = url
        self.headers = headers
        # self.post_data = data
        self.connect = connect

    def get_data(self, data_path):
        headers = self.headers or {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(self.url, headers=headers, timeout=30)
        response.raise_for_status()
        if not response.content:
            raise ValueError("API返回空数据")
        dict_data = json.loads(response.content)
        rows = jsonpath(dict_data, data_path)
        print('rows:', rows)
        return rows

    def post_data(self, data_path):
        response = requests.get(self.url, headers=self.headers, data=self.post_data)
        dict_data = json.loads(response.content)
        rows = jsonpath(dict_data, data_path)
        print('rows:', rows)
        return rows

    # 保存数据到sql
    def parse_data_sql(self, data):
        if data:
            cursor = self.connect.cursor()
            for i in data:
                sql = None
                cursor.execute(sql)
                self.connect.commit()
            cursor.close()

    # 从数据库中获取中奖号
    def get_sql_data(self, sql):
        cursor = self.connect.cursor()
        cursor.execute(sql)
        db_data = cursor.fetchall()
        cursor.close()
        return db_data

    # 关闭数据库连接
    def conn_close(self):
        self.connect.close()




