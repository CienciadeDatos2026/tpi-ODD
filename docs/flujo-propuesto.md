# Flujo propuesto para las siguientes etapas

Este esquema orienta el diseño a partir del caso 9. Es una propuesta para revisar con los datos y las futuras consignas; todavía no hay componentes implementados.

```mermaid
flowchart TD
    C[Catálogo nacional] --> R[0-raw: fuentes originales]
    F[Feed de inmobiliarias] --> R
    N[Red NEA] --> R
    H[Historial de publicación] --> R
    M[CRM: tablas y vínculos por verificar] --> R
    R --> I[1-bronze: ingesta con procedencia]
    I --> A[2-silver: avisos comparables y eventos vinculados]
    A --> D[Pares candidatos de la misma unidad]
    A --> P[Secuencias de posible republicación]
    A --> T[Contraste de campos y texto]
    D --> E[3-gold: propuestas con evidencia e incertidumbre]
    P --> E
    T --> E
    E --> V[Revisión humana y decisión registrada]
    V --> Q[Evaluación y ajuste de criterios]
    E --> U[Consultas y herramientas de etapas posteriores]
```

## Qué conviene preservar desde el principio

- **Registro de origen:** fuente, archivo e identificador original; el identificador de registro se distingue del de propiedad.
- **Tiempo:** fecha de observación/publicación/evento, según su significado real en cada fuente.
- **Transformación:** valor original, valor normalizado y regla aplicada.
- **Propuesta de identidad:** avisos relacionados y evidencia que sostiene o cuestiona que sean la misma unidad.
- **Contradicción:** atributo, valor estructurado y fragmento de texto que permiten revisarla.
- **Republicación:** secuencia de eventos verificable; su motivo y el eventual incumplimiento se evalúan por separado.
- **Revisión:** decisión, persona que revisó y justificación.

Estos son conceptos del diseño, no columnas que ya se hayan encontrado en el paquete. Los esquemas definitivos se definirán después del reconocimiento.

Las responsabilidades de cada capa y las fuentes que se recibirán en `data/0-raw/` están detalladas en [data/README.md](../data/README.md).
