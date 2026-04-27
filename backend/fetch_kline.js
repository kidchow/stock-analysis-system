const https = require('https');

// 从命令行参数获取股票代码
const tsCode = process.argv[2] || '600519.SH';
const days = parseInt(process.argv[3]) || 250;

// 解析 ts_code
const [code, market] = tsCode.split('.');
const secid = (market === 'SH' ? '1' : '0') + '.' + code;

// 计算开始日期
const endDate = new Date();
const startDate = new Date();
startDate.setDate(startDate.getDate() - days * 1.5); // 多取一些

const beg = startDate.toISOString().slice(0, 10).replace(/-/g, '');
const end = endDate.toISOString().slice(0, 10).replace(/-/g, '');

const url = `https://push2his.eastmoney.com/api/qt/stock/kline/get?ut=fa5fd1943c7b386f172d6893dbfba10b&secid=${secid}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=${beg}&end=${end}`;

const options = {
  headers: {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://quote.eastmoney.com/concept/sz300750.html'
  },
  timeout: 15000
};

https.get(url, options, (res) => {
  let data = '';
  res.on('data', (chunk) => { data += chunk; });
  res.on('end', () => {
    try {
      const json = JSON.parse(data);
      const klines = json.data?.klines || [];
      const result = klines.map(line => {
        const p = line.split(',');
        return {
          date: p[0], open: parseFloat(p[1]), close: parseFloat(p[2]),
          high: parseFloat(p[3]), low: parseFloat(p[4]), volume: parseFloat(p[5]),
          amount: parseFloat(p[6]), pct_chg: parseFloat(p[8]), turnover: parseFloat(p[10])
        };
      });
      console.log(JSON.stringify(result));
    } catch (e) {
      console.error('Parse error:', e.message);
      process.exit(1);
    }
  });
}).on('error', (e) => {
  console.error('Request error:', e.message);
  process.exit(1);
});
