from pathlib import Path
import subprocess, random, tempfile, time, statistics, sys, os, json, hashlib, shutil
exe=Path(sys.argv[1]).resolve()
other=Path(shutil.which(sys.argv[2]) or sys.argv[2]).resolve()
tool=exe.name
def fixture(root):
    rng=random.Random(421)
    if tool in ['cleverquery','cleversum']:
        for i in range(150000):
            name=rng.randrange(100000)
            status=rng.choice([200,201,403,404,500])
            if tool=='cleverquery':
                row={'id':i,'user':{'name':f'person_{name:05d}','id':i%2000},'status':status,'path':'/api/v2/user/profile/details','time':1700100000+i,'method':'GET','bytes':i%40000}
                if i==0: f=(root/'access.ndjson').open('wb')
                f.write((json.dumps(row,separators=(',',':'))+'\n').encode())
        if tool=='cleverquery':
            f.close()
            return [('String projection',['access.ndjson'],['-r','.user.name','access.ndjson']),('Compact JSON',['access.ndjson','format'],['-c','.','access.ndjson'])]
        with (root/'data.csv').open('wb') as f:
            for i in range(4571186):
                f.write((f'{i:08},GET,{rng.randrange(1000):03},/api/v1/account/activity/{i:08}/balance\n').encode())
        return [('Sum column 3',['data.csv'],['-F,','{s+=$3} END{print s}','data.csv'])]
    for i in range(512):
        d=root/f'group{i%32:02}'/f'part{i:03}'
        d.mkdir(parents=True)
        for j in range(32):
            (d/('file%03d.%s'%(j,['c','rs','txt','md'][j%4]))).write_text(('function %d %d\n'%(i,j))*16)
    if tool=='dulce':return [('Disk usage',['--json','.'],['--json','.']),('Single worker',['--json','-j','1','.'],['--json','-j','1','.'])]
    if tool=='cleverfind':return [('All files',['.'],['-t','f','','.']),('Only C files',['-g','*.c','.'],['-t','f','-e','c','','.'])]
    return [('List unsorted',['--files','--sort','none','.'],['--files','--sort','none','.']),('List ordered',['--files','--sort','path','.'],['--files','--sort','path','.']),('Search',['-l','function 100 ','.'],['-l','function 100 ','.'])]
def normalize(raw,index,label):
    if tool=='dulce':
        x=json.loads(raw.splitlines()[0])
        if index:
            assert x['error_count']==0
            return [x['disk_bytes'],x['apparent_bytes'],x['file_count']+x['symlink_count']]
        return [x['bytes'],x['apparent'],x['files']]
    if tool=='cleverfind' or label in ('List unsorted','Search'):return sorted(raw.splitlines())
    return raw
results={}
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp).resolve()
    env=dict(os.environ,PWD=str(root),LC_ALL='C',CLEVER_ROOT=str(root) if tool in ('dulce','cleversum','cleverquery') else '/')
    for label,a,b in fixture(root):
        cmds=[[exe,*a],[other,*b]]
        def run(i,check):
            start=time.perf_counter_ns()
            p=subprocess.run(cmds[i],cwd=root,env=env,stdout=subprocess.PIPE if check else subprocess.DEVNULL,stderr=subprocess.PIPE,check=True)
            ms=(time.perf_counter_ns()-start)/1e6
            if p.stderr:raise ValueError(p.stderr[:150])
            return normalize(p.stdout,i,label) if check else ms
        x,y=run(0,True),run(1,True)
        if not x or x!=y:raise ValueError((label,str(x)[:100],str(y)[:100]))
        t=[[],[]]
        for j in range(16):
            for i in [j%2,1-j%2]: t[i].append(run(i,False))
        results[label]=t
        print(label,*[round(statistics.median(m),3) for m in t],flush=True)
Path(tool+'-times.json').write_text(json.dumps(results,indent=2)+'\n')
