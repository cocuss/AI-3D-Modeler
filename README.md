# AI 3D Modeler

Agente local de terminal que convierte una descripción en una escena JSON validada y usa
Blender en modo de línea de comandos para crear un archivo editable `.blend` y una vista
previa `.png`. Ollama y Blender son dependencias externas del entorno de ejecución; el
código de aplicación solo usa la biblioteca estándar de Python.

## Requisitos

- Python 3.9 o posterior.
- Ollama instalado y en ejecución, con un modelo descargado localmente.
- Blender instalado.
- `pytest` para las pruebas unitarias (no se necesita Blender ni Ollama para ejecutarlas).

## Instalación

En PowerShell, desde la carpeta del proyecto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
```

Descarga un modelo compatible en Ollama, por ejemplo `ollama pull llama3.2`, e inicia
Ollama. Comprueba que Blender se puede ejecutar como `blender` desde PowerShell. Si no
está en `PATH`, establece `AI3D_BLENDER_EXECUTABLE` con la ruta a su ejecutable.

## Configuración

La configuración se lee de variables de entorno. Los valores predeterminados son locales
y no incluyen rutas específicas de una máquina:

| Variable | Predeterminado | Descripción |
| --- | --- | --- |
| `AI3D_OLLAMA_URL` | `http://localhost:11434` | URL del servicio local Ollama |
| `AI3D_OLLAMA_MODEL` | `llama3.2` | Modelo instalado en Ollama |
| `AI3D_BLENDER_EXECUTABLE` | `blender` | Comando o ruta del ejecutable Blender |
| `AI3D_OUTPUT_DIR` | `outputs` | Carpeta para `.blend`, `.png` y el registro |
| `AI3D_EXECUTION_TIMEOUT_SECONDS` | `300` | Tiempo máximo para cada llamada externa, de 1 a 3600 segundos |

También se aceptan `OLLAMA_BASE_URL` y `OLLAMA_MODEL` como nombres alternativos.
Si se definen ambas variantes, las variables `AI3D_*` tienen prioridad.

Ejemplo para una sesión de PowerShell:

```powershell
$env:OLLAMA_MODEL = "qwen2.5-coder:3b"
$env:OLLAMA_BASE_URL = "http://localhost:11434"
py main.py
```

Las rutas absolutas solo se configuran en el entorno local; no están codificadas en el
proyecto.

## Uso

```powershell
py main.py
```

Escribe una descripción, por ejemplo: `Crea un robot azul con cabeza cuadrada, torso
rectangular, dos brazos y dos piernas`. Los archivos generados y `ai3dmodeler.log` se
guardan en la carpeta de resultados configurada.

## Formato de escena

Ollama debe devolver únicamente JSON con esta forma:

```json
{
  "version": 1,
  "objects": [
    {
      "name": "Torso",
      "type": "cube",
      "position": [0, 0, 1],
      "dimensions": [1.2, 0.6, 1.5],
      "color": [0.1, 0.3, 0.9]
    }
  ]
}
```

Las dimensiones y posiciones usan unidades de Blender; RGB usa componentes entre `0` y
`1`. Inicialmente se permiten `cube`, `sphere` y `cylinder`, hasta 50 objetos, posiciones
entre -100 y 100 y dimensiones entre 0.05 y 20. Las claves desconocidas, datos inválidos,
nombres repetidos y valores no finitos se rechazan.

## Pruebas

```powershell
py -m pytest
```

Las pruebas unitarias simulan las fronteras de Ollama y Blender mediante dobles de prueba;
no pretenden verificar una instalación real. La prueba de integración final requiere
Ollama en ejecución con el modelo configurado y Blender instalado.

## Seguridad y alcance

El modelo solo proporciona datos JSON. El programa los analiza estrictamente, valida
esquema, geometrías y límites, y después invoca un script fijo de Blender que crea
primitivas conocidas, materiales, cámara e iluminación. No ejecuta Python generado por
el modelo ni acepta de este rutas o comandos. El JSON temporal se elimina tras invocar
Blender. La calidad semántica del modelo 3D depende de la respuesta del modelo local.
