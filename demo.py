"""Automatiza la actividad. Requiere Python 3, Docker y AWS CLI v2."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
from uuid import uuid4

os.chdir(Path(__file__).resolve().parent)
APIS = {'users':8000, 'auth':8001, 'orders':8002, 'products':8003}
CLUSTER = 'integrador-microservicios'
ECR_STACK = 'integrador-micro-ecr'
ECS_STACK = 'integrador-micro-ecs'
STATE = Path('aws-state.json')
parser = argparse.ArgumentParser()
parser.add_argument('accion', choices=['local','publicar','desplegar','estado','pruebas-local','pruebas-aws','persistencia','limpiar'])
parser.add_argument('--region', default='us-east-1')
parser.add_argument('--cidr', help='IP publica en formato x.x.x.x/32; por defecto se detecta automaticamente')
args = parser.parse_args()

def run(*cmd, capture=False, input=None):
    if input is None: print('>', ' '.join(cmd), flush=True)
    result = subprocess.run(cmd, check=True, text=True, input=input, stdout=subprocess.PIPE if capture else None)
    return result.stdout.strip() if capture else None

def aws(*cmd, capture=True):
    return run('aws','--region',args.region,'--no-cli-pager','--output','json',*cmd,capture=capture)

def data(*cmd):
    return json.loads(aws(*cmd))

def deploy(stack, template, *extra):
    aws('cloudformation','deploy','--stack-name',stack,'--template-file',template,'--no-fail-on-empty-changeset',*extra,capture=False)

def identity():
    return data('sts','get-caller-identity')['Account']

def publish():
    account = identity()
    registry=f'{account}.dkr.ecr.{args.region}.amazonaws.com'
    deploy(ECR_STACK,'aws/ecr.json')
    password=run('aws','--region',args.region,'ecr','get-login-password',capture=True)
    run('docker','login','--username','AWS','--password-stdin',registry,input=password)
    tag='v'+time.strftime('%Y%m%d%H%M%S',time.gmtime())
    try:
        for name in APIS:
            image=f'{registry}/integrador-{name}-api:{tag}'
            run('docker','build','--platform','linux/amd64','-t',image,f'{name}-api')
            run('docker','push',image)
            aws('ecr','describe-images','--repository-name',f'integrador-{name}-api','--image-ids',f'imageTag={tag}',capture=False)
        STATE.write_text(json.dumps({'account':account,'region':args.region,'tag':tag}))
    finally:
        run('docker','logout',registry)
    print('Las cuatro imagenes fueron publicadas y verificadas.')

def deploy_ecs():
    state=json.loads(STATE.read_text())
    if state['account']!=identity() or state['region']!=args.region: raise RuntimeError('Cuenta o region distinta de la publicacion')
    cidr=args.cidr
    if not cidr:
        with urlopen('https://checkip.amazonaws.com',timeout=15) as r: cidr=r.read().decode().strip()+'/32'
    net=ipaddress.ip_network(cidr,strict=True)
    if net.version!=4 or net.prefixlen!=32: raise ValueError('Para la demo usa una IPv4 publica /32')
    print('Acceso HTTP limitado a',cidr,'(solo datos ficticios).')
    deploy(ECS_STACK,'aws/ecs.json','--capabilities','CAPABILITY_IAM','--parameter-overrides',f'ImageTag={state["tag"]}',f'ClientCidr={cidr}')
    wait_services()
    endpoints()

def names(): return [n+'-api' for n in APIS]

def wait_services():
    aws('ecs','wait','services-stable','--cluster',CLUSTER,'--services',*names(),capture=False)
    services=data('ecs','describe-services','--cluster',CLUSTER,'--services',*names())['services']
    if len(services)!=4 or any(s['runningCount']!=1 or s['desiredCount']!=1 or s['launchType']!='FARGATE' for s in services):
        raise RuntimeError('No estan los 4 servicios Fargate con una tarea activa')

def endpoints():
    urls={}; tasks={}
    for n,port in APIS.items():
        arns=data('ecs','list-tasks','--cluster',CLUSTER,'--service-name',n+'-api','--desired-status','RUNNING')['taskArns']
        if len(arns)!=1: raise RuntimeError('Se esperaba una tarea de '+n)
        task=data('ecs','describe-tasks','--cluster',CLUSTER,'--tasks',arns[0])['tasks'][0]
        eni=next(d['value'] for a in task['attachments'] for d in a['details'] if d['name']=='networkInterfaceId')
        ip=data('ec2','describe-network-interfaces','--network-interface-ids',eni)['NetworkInterfaces'][0]['Association']['PublicIp']
        urls[n]=f'http://{ip}:{port}'; tasks[n]=arns[0]
        print(n.upper(),urls[n],task['lastStatus'],task['launchType'],flush=True)
    return urls,tasks

def request(url, method='GET', payload=None, expected=200, show=True):
    body=None if payload is None else json.dumps(payload).encode()
    req=Request(url,data=body,method=method,headers={'Content-Type':'application/json'})
    try:
        with urlopen(req,timeout=20) as response: status=response.status; raw=response.read()
    except HTTPError as exc: status=exc.code; raw=exc.read()
    result=json.loads(raw)
    if show: print(f'{method} {url} -> {status} {json.dumps(result,ensure_ascii=False)}',flush=True)
    if status!=expected: raise RuntimeError(f'Esperaba HTTP {expected}, recibio {status}')
    return result

def ready(urls,mode):
    for name,url in urls.items():
        for attempt in range(30):
            try:
                info=request(url,show=False)
                if info['db']!=mode: raise RuntimeError('Modo DB incorrecto')
                print(name,info,flush=True); break
            except (URLError,TimeoutError,ConnectionError):
                if attempt==29: raise
                time.sleep(3)

def tests(urls,mode):
    ready(urls,mode)
    suffix=uuid4().hex[:10]
    user={'nombre':'Estudiante Demo','correo':f'demo-{suffix}@example.com','password':'DemoSoloPruebas!123'}
    cred={'correo':user['correo'],'password':user['password']}
    prod={'nombre':'Producto Demo','precio':2.50,'descripcion':'Integrador','stock':10}
    u=request(urls['users']+'/users','POST',user,201)['id']
    request(urls['auth']+'/register','POST',cred,201)
    request(urls['auth']+'/login','POST',cred)
    request(urls['auth']+'/login','POST',{**cred,'password':'incorrecta'},401)
    p=request(urls['products']+'/products','POST',prod,201)['id']
    order={'usuario_id':u,'producto_id':p,'cantidad':2}
    o=request(urls['orders']+'/orders','POST',order,201)['id']
    items={'users':u,'products':p,'orders':o}
    for name,ident in items.items():
        request(urls[name]+'/'+name)
        request(urls[name]+'/'+name+'/'+str(ident))
    request(urls['users']+'/users/'+str(u),'PUT',{**user,'nombre':'Estudiante Actualizado'})
    request(urls['products']+'/products/'+str(p),'PUT',{**prod,'stock':20})
    request(urls['orders']+'/orders/'+str(o),'PUT',{'estado':'confirmado'})
    # Eliminar registros temporales para comprobar DELETE sin borrar los de persistencia.
    temp_user=request(urls['users']+'/users','POST',{**user,'correo':f'temp-{suffix}@example.com'},201)['id']
    temp_prod=request(urls['products']+'/products','POST',prod,201)['id']
    temp_order=request(urls['orders']+'/orders','POST',order,201)['id']
    for n,i in [('orders',temp_order),('products',temp_prod),('users',temp_user)]:
        url=urls[n]+'/'+n+'/'+str(i); request(url,'DELETE'); request(url,expected=404)
    verify(urls,items,cred)
    print('CRUD y autenticacion correctos. Registros principales conservados:',items)
    return items,cred

def verify(urls,items,cred):
    checks={'users':('nombre','Estudiante Actualizado'),'products':('stock',20),'orders':('estado','confirmado')}
    for n,i in items.items():
        result=request(urls[n]+'/'+n+'/'+str(i)); field,value=checks[n]
        if result[field]!=value: raise RuntimeError('Dato persistente incorrecto: '+n)
    if not request(urls['auth']+'/login','POST',cred)['valido']: raise RuntimeError('Login no persistio')

def status():
    aws('ecs','describe-services','--cluster',CLUSTER,'--services',*names(),'--query','services[].{Servicio:serviceName,Estado:status,Activas:runningCount,Deseadas:desiredCount,Tipo:launchType,Task:taskDefinition}',capture=False)
    endpoints()
    for n in APIS:
        print('\nTABLA',n+'_table')
        # Proyeccion evita mostrar hashes y sales de las cuentas.
        aws('dynamodb','scan','--table-name',n+'_table','--select','COUNT',capture=False)
        aws('dynamodb','scan','--table-name',n+'_table','--projection-expression','id','--limit','10',capture=False)
        print('ROL IAM DE TAREA:')
        service=data('ecs','describe-services','--cluster',CLUSTER,'--services',n+'-api')['services'][0]
        role=data('ecs','describe-task-definition','--task-definition',service['taskDefinition'])['taskDefinition']['taskRoleArn'].split('/')[-1]
        aws('iam','get-role-policy','--role-name',role,'--policy-name','OnlyOwnTable',capture=False)
        print('CLOUDWATCH:')
        aws('logs','tail','/ecs/integrador/'+n+'-api','--since','10m',capture=False)

def persistence():
    wait_services(); urls,old=endpoints(); items,cred=tests(urls,'dynamodb')
    print('Reemplazando las cuatro tareas, sin borrar DynamoDB...')
    for n in APIS: aws('ecs','update-service','--cluster',CLUSTER,'--service',n+'-api','--force-new-deployment','--query','service.serviceName',capture=False)
    wait_services(); newurls,new=endpoints()
    for n in APIS:
        print(n,'ANTERIOR:',old[n],'NUEVA:',new[n])
        if old[n]==new[n]: raise RuntimeError('La tarea no cambio: '+n)
    ready(newurls,'dynamodb'); verify(newurls,items,cred)
    print('PERSISTENCIA VERIFICADA: las cuatro tareas cambiaron y los datos siguen disponibles.')

def cleanup():
    if input('Esto borra las tablas y los recursos de los dos stacks del integrador. Escribe ELIMINAR: ')!='ELIMINAR': return
    for stack in [ECS_STACK,ECR_STACK]:
        aws('cloudformation','delete-stack','--stack-name',stack,capture=False)
        aws('cloudformation','wait','stack-delete-complete','--stack-name',stack,capture=False)
    STATE.unlink(missing_ok=True)
    print('Stacks eliminados. Verifica en la consola que no queden recursos del integrador.')

if __name__=='__main__':
    try:
        if args.accion=='local': run('docker','compose','up','-d','--build'); run('docker','compose','ps')
        elif args.accion=='publicar': publish()
        elif args.accion=='desplegar': deploy_ecs()
        elif args.accion=='estado': status()
        elif args.accion=='pruebas-local': tests({n:f'http://localhost:{p}' for n,p in APIS.items()},'sqlite')
        elif args.accion=='pruebas-aws': tests(endpoints()[0],'dynamodb')
        elif args.accion=='persistencia': persistence()
        elif args.accion=='limpiar': cleanup()
    except (subprocess.CalledProcessError, OSError, ValueError, RuntimeError, KeyError) as exc:
        raise SystemExit(f'ERROR: {exc}')
