# Integrador: Microservicios en AWS ECS con Fargate

Proyecto académico basado en la miniactividad anterior. Se conservan los cuatro lenguajes, puertos y funcionalidades; se agrega DynamoDB como alternativa a SQLite mediante variables de entorno. Auth incorpora `/register` para evitar una cuenta fija con contraseña publicada. No se necesitan Kubernetes ni EKS.

## Arquitectura

| API | Lenguaje | Puerto | SQLite local | DynamoDB en AWS |
|---|---|---:|---|---|
| Users | Python (FastAPI) | 8000 | users.db | users_table |
| Auth | Java (HTTP Server) | 8001 | auth.db | auth_table |
| Orders | Go (net/http) | 8002 | orders.db | orders_table |
| Products | JavaScript (Node.js) | 8003 | products.db | products_table |

```mermaid
flowchart TD
    Local[Docker Compose con SQLite y 4 volumenes] --> ECR[Amazon ECR: 4 repositorios]
    ECR --> ECS[ECS Fargate: 4 servicios independientes]
    ECS --> U[Users 8000] --> UT[users_table]
    ECS --> A[Auth 8001] --> AT[auth_table]
    ECS --> O[Orders 8002] --> OT[orders_table]
    ECS --> P[Products 8003] --> PT[products_table]
    ECS --> CW[CloudWatch Logs]
```

Cada servicio usa su propia imagen y base de datos. Users y Auth son independientes: registrar un usuario en Users no crea una cuenta en Auth. Orders almacena IDs de usuario y producto como referencias informativas, no consulta las otras bases. SQLite y DynamoDB son entornos separados: no se migran automáticamente los datos locales.

## Requisitos

- Docker Desktop activo con contenedores Linux y Docker Compose v2.
- Python 3.10+ (el script usa únicamente biblioteca estándar).
- AWS CLI v2 y una cuenta AWS con permisos para ECR, ECS, EC2/VPC, IAM (crear roles y `iam:PassRole`), DynamoDB, CloudWatch Logs y CloudFormation (incluye los recursos que crea). También puede ser necesario `iam:CreateServiceLinkedRole` para ECS si no existe el rol vinculado al servicio.
- Internet. Región de ejemplo: `us-east-1`. Si el laboratorio impide crear roles o redes, solicita al docente una cuenta o permisos autorizados; el script no puede saltarse estas restricciones.

En Windows: abrir PowerShell en la carpeta que contiene `docker-compose.yml` y `demo.py`. Si `py` no funciona, sustituirlo por `python` en todos los comandos.

```powershell
docker --version
docker compose version
py --version
aws --version
aws sts get-caller-identity
```

Si la última orden falla, configurar la cuenta antes de grabar. Usa `aws configure` para credenciales autorizadas o `aws configure sso` cuando aplique. En AWS Academy, copia las tres variables temporales (incluido el token de sesión) desde AWS Details / AWS CLI al terminal siguiendo las instrucciones del laboratorio. No las grabes, guardes en este proyecto ni subas al repositorio. Nunca compartas claves de AWS.

## 1. Ejecución local

```powershell
py demo.py local
py demo.py pruebas-local
```

Equivale a `docker compose up -d --build` y una prueba HTTP de los cuatro servicios. `docker compose ps` debe mostrar cuatro contenedores activos. Los cuatro volúmenes nombrados conservan SQLite si se recrean los contenedores.

| API | URL local |
|---|---|
| Users | http://localhost:8000/docs |
| Auth | http://localhost:8001/ |
| Orders | http://localhost:8002/orders |
| Products | http://localhost:8003/products |

Para comprobar persistencia local, después de crear datos ejecutar `docker compose down`, luego `docker compose up -d` y abrir nuevamente los endpoints GET. No usar `down -v` si deseas conservar datos.

## 2. Publicar las cuatro imágenes en ECR

```powershell
py demo.py publicar --region us-east-1
```

Crea el stack `integrador-micro-ecr` con los cuatro repositorios `integrador-users-api`, `integrador-auth-api`, `integrador-orders-api`, `integrador-products-api`. Se autentica Docker con `aws ecr get-login-password`, construye imágenes Linux AMD64, etiqueta con una versión, hace push y verifica cada imagen con `describe-images`. La etiqueta, región y cuenta se guardan en `aws-state.json` (excluido de Git). No contiene claves. No borres este archivo antes del despliegue.

## 3. ECS Fargate y DynamoDB

```powershell
py demo.py desplegar --region us-east-1
```

CloudFormation crea `integrador-micro-ecs`: VPC pública de demostración, subred con ruta al Internet Gateway, clúster, cuatro grupos de seguridad, cuatro tablas, cuatro roles IAM de tarea con acceso a una sola tabla, un rol de ejecución para obtener imágenes ECR y enviar logs, cuatro definiciones de tarea y cuatro servicios Fargate con una tarea cada uno (0.25 vCPU, 512 MiB, Linux x86_64). Se habilita IP pública en cada tarea. Solo se permite acceso desde tu IPv4 pública `/32`, detectada por `checkip.amazonaws.com`. Si cambia, volver a ejecutar `desplegar` con la misma etiqueta y `--cidr TU_IP/32` o con la detección automática. No hay balanceador de carga ni NAT Gateway. Las IP cambian cuando se reemplazan las tareas. Para producción se requieren HTTPS, autenticación/autorización y redes adecuadas; este proyecto es una demo con datos ficticios.

Variables de entorno:

| Variable | Local | AWS |
|---|---|---|
| DB_MODE | sqlite | dynamodb |
| DB_PATH | /data/servicio.db | no se utiliza |
| TABLE_NAME | no se utiliza | tabla del servicio |
| AWS_REGION | no necesaria | región del stack |

Las aplicaciones obtienen credenciales automáticamente del rol IAM de ECS (sin access key en el código). Las claves de partición son `id` numérico para Users, Orders y Products, y `id` de texto para Auth (`account#correo`, `login#uuid`). DynamoDB usa capacidad bajo demanda. Los IDs de SQLite son consecutivos y en la nube son enteros aleatorios positivos con escritura condicional para evitar sobrescrituras. El control de correo duplicado en Users usa Scan y es adecuado solo para pruebas sin concurrencia; no es un mecanismo de unicidad transaccional para producción.

## 4. Validación y persistencia

```powershell
py demo.py pruebas-aws --region us-east-1
py demo.py estado --region us-east-1
py demo.py persistencia --region us-east-1
```

`pruebas-aws` encuentra las IP reales, verifica que cada API anuncia DynamoDB, ejecuta POST/GET/PUT/DELETE y comprueba login válido e inválido. Conserva registros principales y elimina otros temporales. `estado` muestra servicios, IP, conteos de tablas, claves de muestra (sin hashes), política IAM por servicio y logs. `persistencia` crea un conjunto nuevo, comprueba datos, solicita un despliegue nuevo de cada servicio, espera estabilidad, descubre las IP nuevas, compara los ARN de las cuatro tareas y vuelve a leer los mismos IDs y autenticar la misma cuenta. Solo imprime la confirmación de persistencia cuando se verificaron todas las condiciones.

En la consola AWS, seleccionar la misma región:
- ECR > Private repositories: cuatro repositorios, cada uno con una imagen publicada.
- ECS > Clusters > integrador-microservicios > Services: cuatro servicios, una tarea Running por servicio, tipo Fargate. Abrir una definición y mostrar variables DB_MODE y TABLE_NAME.
- DynamoDB > Tables > Explore table items: cuatro tablas y datos de las pruebas (evitar mostrar hashes si no es necesario).
- IAM > Roles: roles de tarea con política OnlyOwnTable y ARN de la tabla correspondiente.
- CloudWatch > Log groups: `/ecs/integrador/users-api`, `/ecs/integrador/auth-api`, `/ecs/integrador/orders-api`, `/ecs/integrador/products-api`.

### Endpoints

| API | Método y ruta | Cuerpo de ejemplo |
|---|---|---|
| Todas | GET / | Ninguno; muestra modo DB |
| Users | POST /users; PUT /users/{id} | `{"nombre":"Demo","correo":"demo@example.com","password":"SoloPrueba123!"}` |
| Users | GET /users; GET /users/{id}; DELETE /users/{id} | Ninguno |
| Auth | POST /register; POST /login | `{"correo":"demo@example.com","password":"SoloPrueba123!"}` |
| Orders | POST /orders | `{"usuario_id":1,"producto_id":1,"cantidad":2}` |
| Orders | PUT /orders/{id} | `{"estado":"confirmado"}` |
| Orders | GET /orders; GET /orders/{id}; DELETE /orders/{id} | Ninguno |
| Products | POST /products; PUT /products/{id} | `{"nombre":"Demo","precio":2.5,"descripcion":"Prueba","stock":10}` |
| Products | GET /products; GET /products/{id}; DELETE /products/{id} | Ninguno |

Usa los IDs que devuelve el POST, no necesariamente 1. Las contraseñas son ejemplos de prueba, no credenciales AWS. Users y Auth almacenan hashes PBKDF2 con sal, no contraseñas en texto plano. Auth registra intentos de login; no emite tokens (no requerido por la actividad anterior).

## 5. Limpieza (después de grabar y confirmar entrega)

```powershell
py demo.py limpiar --region us-east-1
docker compose down
```

Confirmar escribiendo `ELIMINAR`. Elimina ambos stacks, incluyendo tablas y sus datos, servicios, logs, VPC y repositorios ECR con imágenes. No elimina otros stacks. Las revisiones de tareas pueden quedar inactivas y el rol de servicio vinculado de ECS es compartido. Verifica en AWS que los stacks hayan desaparecido y no queden recursos facturables. Si hubo un error de despliegue, revisa primero CloudFormation > Events; no borres recursos ajenos. Fargate, almacenamiento, IPv4 pública y otros servicios pueden generar cargos.

## Archivos

- `users-api/`, `auth-api/`, `orders-api/`, `products-api/`: código, Dockerfiles y dependencias.
- `docker-compose.yml`: cuatro contenedores y cuatro volúmenes SQLite.
- `aws/ecr.json`: infraestructura ECR.
- `aws/ecs.json`: infraestructura VPC, ECS, DynamoDB, IAM y CloudWatch.
- `demo.py`: automatización y validación real.
- `GUIA_VIDEO.md`: pasos para grabar el video.

## Referencias

- https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-tasks-services.html
- https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_execution_IAM_role.html
- https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-cloudformation-cli.html
- https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html
- https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-ecr-repository.html
