"""Loopback demo. Uploaded files stay in per-job working directories."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .checker import verify
from .scenarios import available, mutate

WEB = Path(__file__).parent/'web'

def create_app(dataset=Path('outputs'), runs=Path('work/checker-runs')):
    os.environ.setdefault('OMP_THREAD_LIMIT','1')
    dataset,runs=dataset.resolve(),runs.resolve()
    manifest=json.loads((dataset/'dataset'/'manifest.json').read_text())
    fixtures={case['document_id']:case for case in manifest}
    jobs={}
    lock=Lock()

    @asynccontextmanager
    async def lifespan(app):
        executor=ThreadPoolExecutor(max_workers=2)
        app.state.executor=executor
        yield
        executor.shutdown(wait=True)

    app=FastAPI(title='Citation checker',lifespan=lifespan)
    app.mount('/static',StaticFiles(directory=WEB),name='static')

    @app.get('/')
    def home():
        return FileResponse(WEB/'index.html')

    @app.get('/api/documents')
    def documents():
        return manifest

    def fixture(document_id):
        if document_id not in fixtures:
            raise HTTPException(404,'Unknown sample')
        path=dataset/'dataset'/fixtures[document_id]['file']
        claims=json.loads((dataset/'parser-results'/f'{document_id}.json').read_text())
        return path,claims

    @app.get('/api/documents/{document_id}/scenarios')
    def scenarios(document_id: str):
        _,claims=fixture(document_id)
        return list(available(claims))

    def update(job, **values):
        with lock:
            jobs[job].update(values)

    def read_job(job):
        with lock:
            if job not in jobs:
                raise HTTPException(404,'Unknown job')
            return dict(jobs[job])

    def run(job, pdf, claims, output):
        try:
            update(job,state='running')
            report=verify(pdf,claims,output,lambda stage:update(job,stage=stage))
            if report.status=='error' or report.input_status=='invalid':
                update(job,state='error',stage=report.input_findings[0].detail,verdict=report.status,has_report=True)
            else:
                update(job,state='complete',stage='Verification complete',verdict=report.status,has_report=True)
        except Exception as exc:
            update(job,state='error',stage=f'Unable to complete job ({type(exc).__name__}).')

    @app.post('/api/jobs',status_code=202)
    def create_job(document_id: str=Form(''), scenario: str=Form('original'),
                   pdf: UploadFile | None=File(None), claims: UploadFile | None=File(None)):
        if document_id and not (pdf or claims):
            path,data=fixture(document_id)
            try:
                claims_bytes=json.dumps(mutate(data,scenario)).encode()
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
            pdf_bytes=None
        elif not document_id and pdf and claims and scenario=='original':
            pdf_bytes=pdf.file.read(25*1024*1024+1)
            claims_bytes=claims.file.read(8*1024*1024+1)
            if len(pdf_bytes)>25*1024*1024 or len(claims_bytes)>8*1024*1024:
                raise HTTPException(413,'PDF limit is 25 MiB and JSON limit is 8 MiB')
        else:
            raise HTTPException(422,'Choose a sample or upload both a PDF and parser JSON')
        job=uuid4().hex
        folder=runs/job
        folder.mkdir(parents=True)
        if pdf_bytes is not None:
            path=folder/'input.pdf'
            path.write_bytes(pdf_bytes)
        input_json=folder/'input.json'
        input_json.write_bytes(claims_bytes)
        with lock:
            jobs[job]={'id':job,'state':'queued','stage':'Queued','has_report':False}
        app.state.executor.submit(run,job,path,input_json,folder)
        return read_job(job)

    @app.get('/api/jobs/{job}')
    def status(job: str):
        return read_job(job)

    @app.get('/api/jobs/{job}/{artifact}')
    def artifact(job: str,artifact: str):
        current=read_job(job)
        if not current['has_report'] or not re.fullmatch(r'(?:report\.(?:json|html)|(?:page|crop)-[1-9][0-9]*\.png)',artifact):
            raise HTTPException(404,'Artifact not found')
        path=runs/job/artifact
        if not path.is_file():
            raise HTTPException(404,'Artifact not found')
        return FileResponse(path,headers={'Cache-Control':'no-store'})

    return app
