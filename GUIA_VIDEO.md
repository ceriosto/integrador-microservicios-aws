# Guía para el video demostrativo

Preparación: abre Docker Desktop, inicia tu sesión AWS en la terminal y comprueba `aws sts get-caller-identity`. No grabes la configuración de claves. Abre el repositorio en VS Code y la consola AWS en la región `us-east-1` (o la región autorizada del laboratorio; usa la misma en todos los comandos). Usa OBS, la herramienta de recortes de Windows o Xbox Game Bar. Puedes grabar segmentos reales y cortar los períodos de espera. No simules resultados ni presentes capturas ajenas como ejecución propia.

## Escena 1 — Presentación y prueba local

Mostrar el repositorio, los cuatro directorios, Dockerfiles y docker-compose.yml con volúmenes. En la terminal ejecutar:

```powershell
py demo.py local
py demo.py pruebas-local
```

Cuando estén arriba, mostrar Docker Desktop o `docker compose ps`. Abrir `http://localhost:8000/docs` y los endpoints de la tabla del README.

Narración: "El proyecto reutiliza cuatro APIs independientes. Cada una tiene su propio Dockerfile y volumen SQLite. Ejecutamos Docker Compose y probamos operaciones CRUD y autenticación."

## Escena 2 — Amazon ECR

```powershell
py demo.py publicar --region us-east-1
```

Puedes cortar el tiempo de construcción y subida, pero muestra el comando y su resultado real. En ECR abrir los cuatro repositorios y una etiqueta de imagen.

Narración: "El script crea los repositorios, construye y publica las cuatro imágenes. ECR almacena las imágenes que Fargate utilizará."

## Escena 3 — Fargate, DynamoDB e IAM

```powershell
py demo.py desplegar --region us-east-1
```

Mostrar CloudFormation, el clúster `integrador-microservicios` y los cuatro servicios `Running`. Mostrar un task definition y sus variables `DB_MODE=dynamodb` y `TABLE_NAME`. Abrir DynamoDB y mostrar las cuatro tablas; abrir un rol de tarea y comprobar que solo permite acceder al ARN de su tabla. Cada grupo de seguridad permite el puerto de su API desde tu IP pública.

Narración: "Las cuatro tareas se ejecutan en Fargate. La selección de base de datos se hace por variables de entorno. Cada API tiene una tabla DynamoDB independiente y un rol con permisos limitados."

## Escena 4 — Pruebas, registros y datos AWS

```powershell
py demo.py pruebas-aws --region us-east-1
py demo.py estado --region us-east-1
```

Mostrar los resultados HTTP reales (201, 200, 401 del login inválido, 404 tras eliminar). Abrir una de las IP mostradas con su puerto en el navegador; mostrar JSON. Abrir DynamoDB > Explore table items para enseñar los registros y CloudWatch > Log groups para mostrar logs reales de las APIs. No uses contraseñas reales.

Narración: "Las operaciones HTTP se ejecutan contra las tareas públicas. DynamoDB conserva los datos de cada servicio y CloudWatch registra la ejecución."

## Escena 5 — Persistencia después del reemplazo

```powershell
py demo.py persistencia --region us-east-1
```

El script crea registros nuevos, ejecuta CRUD, reemplaza las cuatro tareas y espera a que ECS esté estable. Cortar únicamente el período de espera. Mostrar los ARN anteriores y nuevos, los GET con los mismos identificadores, el login correcto y la confirmación final (solo aparece si pasan las pruebas).

Narración: "Reemplazamos las tareas. Aunque sus identificadores e IP cambian, la información se mantiene en DynamoDB y vuelve a consultarse correctamente."

## Cierre

"La arquitectura cumple la transición de Docker Compose con SQLite hacia ECS Fargate con DynamoDB, manteniendo la independencia de los cuatro servicios."

Tras grabar y comprobar que se ve todo, limpiar los recursos con `py demo.py limpiar --region us-east-1` (borra las tablas). No incluir una afirmación de éxito en el video si alguno de los comandos falla; revisar CloudFormation Events y corregir primero. La duración depende de la cuenta, conexión y creación de recursos; se pueden editar esperas sin alterar la evidencia.
