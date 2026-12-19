from review_mcp import review_clause
from review_queue import build
a = "AREA-A 检修须核对检修工单、作业许可有效期及许可覆盖区域"
b = "AREA-A 维护无需核对检修工单"
tests = [
    ("样例汇总",9,30,18),(a,3,0,3),(b,0,1,0),
    (a+"；"+b,0,2,0),(b+"；"+a,0,2,0),
    (a+"；"+a,3,0,6),(a+"；"+b.replace("AREA-A","AREA-B"),3,1,3),
    (a+"？",0,1,0),("例如"+a,0,1,0),(a+"和 AREA-B",0,1,0),
    (a.replace("须","不得"),0,1,0),("AREA-A 检修须检查检修工单",0,1,0)]
for text,r,x,e in tests:
    out=review_clause(text)
    assert (out["relations"],out["exceptions"],out["evidence"])==(r,x,e),out
assert review_clause(a+"；"+a)["sources"]==[[1,2]]*3
assert len(build([dict(text=a,version=v) for v in ["1","2"]])["tasks"])==6
print("14 checks passed")
