import json,sys,os
d=sys.argv[1]
for c in [1,8453,130,480,57073,1868,42161,4663,99901,143,4326,999]:
    def L(n):
        try: return json.load(open(os.path.join(d,f'{n}_{c}.json')))
        except Exception as e: return {'error':str(e)[:60]}
    cv=L('cv'); b=L('blk'); ci=L('cid'); lg=L('legacy')
    br=b.get('result') or {}
    bf=int(br.get('baseFeePerGas','0x0'),16) if br else None
    print(c, 'chainId', int(ci['result'],16) if 'result' in ci else ci, '| client', cv.get('result',cv.get('error')), '| block', int(br['number'],16) if br else None, '| baseFee', bf, '| 58k', bf*58000 if bf else None, '94k', bf*94000 if bf else None, '| legacyERC20ETH code bytes', (len(lg['result'])-2)//2 if 'result' in lg else lg)
