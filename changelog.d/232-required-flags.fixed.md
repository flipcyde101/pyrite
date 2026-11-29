- The merged field list of a type (`KBSchema.type_fields`) now marks a name in the type's
  `required:` list as required, as validation already refused it empty. A plugin field
  declared `required: true` is now refused when empty; no shipped plugin declares one
  (#232).
