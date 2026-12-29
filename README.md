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

## Diseños y geometría

Ollama devuelve JSON de diseño, nunca código ejecutable. Para una mesa se recomienda el
generador paramétrico; el motor geométrico deriva la posición de cada pieza y la escena
se valida antes de invocar Blender:

```json
{
  "version": 1,
  "objects": [],
  "generators": [
    {
      "type": "table",
      "parameters": {
        "length": 1.2,
        "width": 0.7,
        "height": 0.75,
        "top_thickness": 0.04,
        "leg_thickness": 0.06,
        "leg_margin": 0.06,
        "color": [0.36, 0.18, 0.07],
        "material": "wood",
        "roughness": 0.55,
        "metallic": 0.0,
        "bevel": 0.005
      }
    }
  ]
}
```

Las dimensiones paramétricas de mesa están en metros. Se generan un tablero y cuatro patas
simétricas, con contacto entre las piezas y patas apoyadas en Z=0. El validador rechaza
dimensiones incompatibles, márgenes que no caben, materiales desconocidos y valores
numéricos fuera de rango. Actualmente la mesa es el único generador especializado; no se
asume que las demás solicitudes sean mesas.

Para cualquier otro objeto se mantiene el formato de primitivas y se amplía con
`ellipsoid`, `ico_sphere`, `cone` y `torus`, además de mallas editables, curvas, perfiles de
revolución (`lathe`) y formas tubulares barridas (`sweep`). Así se pueden descomponer
muebles, lámparas y formas orgánicas en piezas estructurales, siluetas y detalles; el
modelo elige las herramientas por componente en vez de resolver todo con cubos, esferas y
cilindros.

El flujo de trabajo común es: interpretar la intención, descomponer en componentes,
elegir una representación por pieza, posicionar y revisar proporciones, validar límites y
construir/renderizar en Blender. Las piezas admiten rotación, materiales y, para mallas,
una lista acotada de modificadores permitidos (bevel, subdivision, solidify, mirror,
decimate y array). Las dimensiones, coordenadas, caras, índices y complejidad total se
validan antes de iniciar Blender.
Los acabados disponibles incluyen madera, piedra, tela, cuero, vidrio y metales como oro,
plata, bronce y cobre; Blender configura Shader Nodes y parámetros físicamente relevantes
para cada categoría.

Las dimensiones y posiciones se expresan en metros/unidades de Blender; RGB usa
componentes entre `0` y `1`. Se admiten hasta 50 componentes, posiciones entre -100 y 100,
dimensiones primitivas entre 0.05 y 20, hasta 5000 vértices y 8000 caras por malla. Las
claves desconocidas, datos inválidos, nombres repetidos, valores no finitos y operaciones
fuera de la lista permitida se rechazan. Cuando una malla trae caras ausentes o índices
incorrectos, el sistema registra una advertencia y reconstruye su envolvente convexa. Si
faltan datos de un lathe, sweep, curve o mesh, se usa una forma genérica acotada y se
registra una advertencia; ese respaldo evita una caída, pero puede simplificar el diseño.
El módulo `geometry_engine.py` expone bounding boxes, anclajes, alineación, colocación
relativa, contacto, intersección, restricciones y construcción de mallas por revolución y
barrido. Si la escena aún no valida, el agente pide hasta tres correcciones acotadas a
Ollama y vuelve a comprobar toda la salida.

Ollama solo produce datos declarativos validados; el programa no ejecuta Python arbitrario
ni expone todas las operaciones internas de Blender. La lista segura de constructores y
modificadores se amplía en código cuando se añaden capacidades.

Si Ollama incluye generadores redundantes de primitivas junto con objetos válidos, se
registrará una advertencia y se usarán los objetos.

El trabajador crea materiales con Shader Nodes Principled, roughness y metallic
configurables, variación de color y bump procedurales para madera. Aplica bevel y
normales ponderadas en componentes compatibles, usa iluminación de estudio de tres
luces y ajusta la cámara a los límites reales del conjunto. Los archivos `.blend`
resultantes conservan los objetos, materiales y modificadores editables.

## Pruebas

```powershell
py -m pytest
```

Las pruebas unitarias de geometría, validación, agente y fronteras externas se ejecutan sin
Ollama ni Blender:

```powershell
py -m pytest
```

Para verificar la integración real, inicia Ollama con el modelo configurado y ejecuta
`py main.py` con Blender instalado. Las pruebas unitarias no simulan una ejecución real de
Blender.

## Seguridad y alcance

El modelo solo proporciona datos JSON. El programa los analiza estrictamente, valida
esquema, geometrías y límites, y después invoca un script fijo de Blender que crea
primitivas conocidas, materiales, cámara e iluminación. No ejecuta Python generado por
el modelo ni acepta de este rutas o comandos. El JSON temporal se elimina tras invocar
Blender. La calidad semántica del modelo 3D depende de la respuesta del modelo local.
