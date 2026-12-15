from server import app,b,uvicorn,HTMLResponse
from fastapi import FastAPI
test=FastAPI()
@test.get('/')
def index():return HTMLResponse(b.read(b.root/'bench.html'))
@test.post('/log')
def log(d:dict):
 b.write(b.root/'browser.json',d)
 return True
test.mount('/',app)
if __name__=='__main__':uvicorn.run(test,host='127.0.0.1',port=18124)
