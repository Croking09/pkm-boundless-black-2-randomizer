# Randomizador de Boundless Black 2

Herramienta de línea de comandos que genera una ROM randomizada de Boundless Black 2 y un informe JSON con los resultados de la semilla.

## Requisitos

- [Node.js](https://nodejs.org/) disponible desde la terminal. Compruébalo con `node --version`. La herramienta usa módulos incluidos en Node.js y se ejecuta directamente, sin instalar dependencias con npm.
- Una ROM `.nds` con el parche de **Boundless Black 2 v1.0.4** ya aplicado. El programa verifica el SHA-256 para reconocer las ediciones compatibles. [Descarga y parche oficial del hack](https://magickappy.github.io/boundless-black-2/download/)
- Un emulador de Nintendo DS para jugar el resultado y espacio libre para guardar otra ROM de aproximadamente **512 MiB**, además del informe JSON.

## Uso rápido

Abre una terminal en la carpeta que contiene `randomize.mjs` y ejecuta este comando para usar todas las categorías de randomización y los modos adicionales.

```powershell
node randomize.mjs "Boundless Black 2 v1.0.4.nds" "Boundless Black 2 randomizado.nds" "mi-semilla" --all --bst=30 --catch-em-all --no-trainer-items
```

Puedes elegir cualquier texto como semilla. La misma ROM base, semilla, opciones y versión del randomizador reproducen el mismo resultado. Usa un nombre de salida nuevo, ya que el programa evita sobrescribir archivos existentes.

Abre la ROM de salida en el emulador. Empieza una partida nueva para ver la selección de iniciales randomizada.

## Opciones

Con solo los tres argumentos obligatorios se randomizan los encuentros salvajes. Puedes combinar las opciones de la tabla o usar `--all` para activar las diez categorías.

| Opción           | Qué cambia                                                                                                                                                                                                                  |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--wild`         | Especies y formas de los encuentros salvajes, con los niveles y las tasas de encuentro originales.                                                                                                                          |
| `--events`       | Cambia los encuentros estáticos, huevos y regalos normales verificados, como el Deerling del centro de investigación. Se preservan Pikachu Cosplay, los Pikachu del PWT, los regalos variocolor garantizados y los regalos de Kubfu y Floette ligados a sus misiones. |
| `--starters`     | Tres iniciales distintos, cada uno en la primera etapa de una línea de tres etapas. A nivel 5 tienen al menos dos movimientos distintos y al menos uno hace daño. El margen de BST por defecto es de 20 puntos.             |
| `--trainers`     | Especies de los equipos de entrenadores compatibles, conservando niveles y tamaño del equipo. También cambia los repertorios de rivales del PWT, Metro Batalla y Torre Negra en v1.0.4. |
| `--moves`        | Movimientos por nivel, sorteados por Pokémon y forma. Conserva los niveles de aprendizaje y reserva un puesto para cada movimiento necesario para evolucionar. |
| `--abilities`    | Habilidades sorteadas por Pokémon y forma, incluidas las megaevoluciones. Se preservan los puestos vacíos y las habilidades protegidas, como Superguarda.                                                                   |
| `--tm-compat`    | Qué MT puede aprender cada Pokémon o forma dentro de las primeras 95. Se conserva la cantidad de MT compatibles y se mantienen las MO y las MT de utilidad de campo.                                                        |
| `--tm-moves`     | Qué movimiento enseña cada MT. En v1.0.4 baraja 116 de las 119 y actualiza sus descripciones. Las primeras 95 reciben el color correspondiente y las MT96–119 conservan su icono original. Se preservan las MO y tres MT de utilidad de campo. |
| `--ground-items` | Sortea por separado las 226 ubicaciones elegibles de objetos visibles y ocultos, usando un conjunto de objetos comunes ya presentes en el suelo del hack.                                                                   |
| `--shops`        | Cambia inventarios y precios en tiendas secundarias, incluidas las de MT e inciensos. Sustituye el correo de mostradores secundarios por consumibles y garantiza la venta de cada objeto evolutivo identificado y del Linking Cord. Se preservan las tiendas de suministros básicos. |

### Modos adicionales

Estas opciones se añaden explícitamente, incluso cuando usas `--all`.

| Opción               | Qué hace                                                                                                                                                                                                                                                                                         |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `--bst=N`            | Fija la diferencia máxima en puntos respecto al total de estadísticas base (BST) de cada Pokémon original. Se aplica a salvajes, eventos, entrenadores e iniciales. Usa `--bst=0` para exigir un total idéntico. Si el margen impide elegir tres iniciales válidos, el programa indica el error. |
| `--catch-em-all`     | Activa los encuentros salvajes y prioriza la variedad de especies y su reparto entre zonas. En v1.0.4 incluye también las familias evolutivas de los Pokémon salvajes. El informe lista las especies que no pudieron asignarse con el límite de BST elegido. |
| `--no-trainer-items` | Retira los objetos equipados de los equipos de entrenadores compatibles. Se puede usar por sí sola para conservar las especies de esos equipos.                                                                                                                                                  |

Los NPC conservan los objetos que entregan. Si activas `--tm-moves`, una MT de regalo puede enseñar un movimiento diferente con el mismo número de MT.

### Ejemplos

Solo iniciales, con un margen de 20 puntos de BST.

```powershell
node randomize.mjs "Boundless Black 2 v1.0.4.nds" "Boundless Black 2 iniciales.nds" "mi-semilla" --starters --bst=20
```

Solo encuentros salvajes, con el modo Atrápalos a todos.

```powershell
node randomize.mjs "Boundless Black 2 v1.0.4.nds" "Boundless Black 2 encuentros.nds" "mi-semilla" --catch-em-all
```

## Informe JSON

Junto a la ROM de salida se crea un archivo con el mismo nombre más `.json`, por ejemplo `Boundless Black 2 randomizado.nds.json`. El índice del principio indica la ruta de cada sección. Las fichas de Pokémon reúnen habilidades, movimientos por nivel y MT compatibles con el nombre de cada movimiento. Los encuentros se organizan por zona, los equipos por entrenador y los inventarios por tienda.

El informe también registra la semilla, las opciones activadas y los SHA-256 de la ROM de entrada y de salida.

## Cómo se localizan los datos

El randomizador abre los archivos NARC por su ruta interna en NitroFS, por ejemplo `a/1/2/7` para los encuentros salvajes. Lee la tabla de nombres y la tabla de asignación de la ROM para encontrar cada archivo. Las rutas principales están en `boundless.mjs` y el lector está en `nds.mjs`.

Los campos de cada registro se leen con desplazamientos relativos. Los parches de scripts y de código ARM9 dependen del formato de las versiones compatibles, que se siguen identificando por SHA-256.
