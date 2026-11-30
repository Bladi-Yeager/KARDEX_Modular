# KARDEX Agrícola | Registro de productores y entregas

Una empresa del Trópico de Cochabamba recibe café, té y flor de Jamaica de sus productores. KARDEX registra quién entregó la materia prima, de qué finca provino, cuántos kilogramos aceptó la planta y cuánto recibió el productor por cada entrega.

**¿Cuánto té entregó Elena en noviembre y cuánto le queda por cobrar?** La planta registra cada entrega con su importe y Administración anota lo que pagó. El agricultor puede consultar el resultado desde su cuenta.

## Modelo de la base de datos

El diagrama muestra las tablas principales de MySQL que intervienen en una entrega. Las flechas van de la tabla referenciada a la que guarda su clave. Junto a cada flecha se indica cuántos registros pueden depender de uno de origen.

[![Diagrama de nueve tablas. Usuarios, fincas, cosecheros y productos identifican la entrega en cosechas. Por un lado se sigue el lote hasta el secado y por otro se sigue el titular hasta los pagos.](docs/modelo-entregas.svg)](docs/modelo-entregas.svg)

- **Quién entregó y de dónde vino.** En `cosechas`, las claves `cosechero_id`, `finca_id` y `producto_id` identifican a la persona, la finca y el producto. La misma fila conserva el peso recibido en `recibida` y el importe en `monto_bs`. Dos agricultores con el mismo apellido conservan historiales distintos.
- **Qué pasó con el producto.** Al confirmar la recepción se crea un lote. A las existencias entra la cantidad aceptada. Si se seca una parte, `acopio_secados` guarda los kilos frescos procesados y los kilos secos obtenidos en esa tanda.
- **A quién se le debe y cuánto.** `acopio_titulares` vincula la entrega con la cuenta del agricultor. Cada abono se guarda en `acopio_pagos` con una referencia de comprobante. Una entrega admite varios abonos y la base impide repetir una referencia dentro de la misma entrega.

[Modelos de fincas, productos y lotes](src/modules/inventory/infrastructure/models_db.py) · [Modelos de entregas, pagos y secado](src/modules/kardex/infrastructure/models_db.py) · [Consulta que calcula el resumen mensual](src/modules/kardex/acopio.py)

## Las entregas de Elena

En este ejemplo ficticio, **Elena Vargas** trae hoja fresca de té de la finca n.º 7. La planta acepta los dos envíos completos. Se acordaron **Bs 3 por kg** y el operador registra el importe total de cada entrega en bolivianos.

| Fecha de ingreso | Lote | Té aceptado | Importe | Pago registrado | Por cobrar |
| --- | --- | ---: | ---: | ---: | ---: |
| 5 de noviembre de 2026 | TE-EL-01 | 20 kg | Bs 60 | Bs 60 | Bs 0 |
| 12 de noviembre de 2026 | TE-EL-02 | 30 kg | Bs 90 | Bs 40 | Bs 50 |
| **Total** | | **50 kg** | **Bs 150** | **Bs 100** | **Bs 50** |

**¿De dónde salen los Bs 50?** La primera entrega ya está pagada. De los Bs 90 que vale la segunda, Elena recibió Bs 40. Después de verificar los pagos de ambas entregas, Administración confirma el historial y Elena ve los **Bs 50 pendientes**. Mientras el importe o los pagos sigan sin confirmar, el portal muestra **Por confirmar**.

![Portal del agricultor. Resumen de noviembre con dos entregas ficticias de té, 50 kg frescos, Bs 150 de importe, Bs 100 pagados y Bs 50 por cobrar.](docs/elena-resumen-mensual.png)

## Recorrido para la exposición

| Quién interviene | Qué mostrar en pantalla | Qué explica |
| --- | --- | --- |
| **Administrador** | **Afiliaciones → Solicitudes pendientes** | Aprueba la cuenta de Elena y le asigna una finca activa y libre. Así se sabe de dónde vienen sus entregas. |
| **Operador de planta** | **Recepción de materia prima** | Selecciona la finca y el té. Registra peso fresco, rechazo si corresponde, código de lote e importe de cada entrega. |
| **Administrador** | **Importes y pagos** | Abre cada entrega, registra su abono con la referencia del comprobante y confirma que revisó todos los pagos. |
| **Agricultora** | **Mis entregas → Resumen mensual de mis entregas** | Elige noviembre de 2026 y consulta sus kilos, sus pagos y el saldo. Cada cifra se puede rastrear hasta una de las dos entregas. |

## Instalación y consulta técnica

La aplicación es un monolito modular con FastAPI y SQLAlchemy. Docker Compose inicia la aplicación y MySQL 8. Cada instalación corresponde a una empresa.

<details>
<summary><strong>Iniciar el sistema y crear las cuentas</strong></summary>

1. Copia `.env.example` a `.env`. Configura `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` y una `SECRET_KEY` aleatoria de al menos 32 caracteres. Si ya tienes un volumen MySQL, usa sus credenciales actuales.
2. Ejecuta `docker compose up -d --build`.
3. Para la primera cuenta administrativa, ejecuta `docker compose exec web python -m src.core.provision admin admin-planta "Administrador de planta"`. El comando solicita la contraseña de forma interactiva. Desde **Cuentas**, el administrador puede dar de alta al operador. Para habilitar Dirección, usa `docker compose exec web python -m src.core.provision jefe direccion "Responsable de dirección"`.
4. Abre `http://localhost:8001` en el servidor. Administración está en `/admin`, el operador en `/operador`, el agricultor en `/portal` y Dirección en `/jefe`. El agricultor puede solicitar acceso desde su portal. Su primer ingreso queda habilitado cuando el administrador aprueba la solicitud.
5. Para habilitar phpMyAdmin en el equipo servidor, ejecuta `docker compose --profile diagnostico up -d phpmyadmin` y abre `/creador`. La documentación de la API está en `/docs`.

</details>

<details>
<summary><strong>Inventario, registros históricos y pruebas</strong></summary>

- **Inventario.** El Kardex registra las entradas, los despachos y las mermas por lote y unidad. Un rechazo total conserva su comprobante. El cierre diario resume los movimientos por producto. Las tablas con **Descargar Excel** respetan los filtros y permisos de la vista.
- **Consultas adicionales.** La bitácora por parcela vincula aplicaciones, incidencias y superficie cosechada. Dirección consulta el rendimiento y los resultados por lote y período. Los despachos del Kardex y las ventas financieras se registran por separado.
- **Históricos.** Antes de actualizar una instalación, respalda el volumen MySQL. El arranque aplica las migraciones. Revisa el titular al reasignar una finca. Los importes y pagos históricos pendientes se verifican con sus respaldos.
- **Pruebas de la API.** En un entorno de desarrollo, instala las dependencias y ejecuta las pruebas con una base SQLite temporal.

```sh
python -m pip install -r requeriment.txt httpx tzdata
python -m unittest discover -s tests -v
```

[Configuración de los servicios](docker-compose.yml) · [Migraciones](src/core/migrate.py) · [Pruebas del registro y los permisos](tests/test_operacion.py)

</details>
