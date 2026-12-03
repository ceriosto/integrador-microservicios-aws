# Validación previa a la entrega

Comprobaciones realizadas durante la preparación del ZIP:
- Users API: prueba local de creación, consulta, actualización, eliminación y 404 posterior mediante FastAPI TestClient y SQLite: correcta.
- Products API: prueba local HTTP de creación, consulta, actualización, eliminación y 404 posterior mediante Node.js y SQLite: correcta.
- Sintaxis de Python y JavaScript: correcta.
- Archivos JSON de CloudFormation y YAML de Compose: lectura correcta.
- Formato/sintaxis de Go: gofmt correcto. La compilación completa requiere descargar dependencias externas; la red del entorno de preparación no permitió acceder al proxy Go.
- Java: no se ejecutó Maven en el entorno de preparación. Debe compilarse con Docker.
- Docker Compose, publicación en ECR y despliegue Fargate: pendientes de ejecutar en una cuenta AWS autorizada con Docker y AWS CLI. No se afirma que estén desplegados ni que el video esté grabado.

Los scripts verifican el estado real y se detienen si una prueba o comando falla. Consulta README.md y GUIA_VIDEO.md para completar la validación.
