"""Header constants ported from official Il2CppDumper HeaderConstants.cs."""
# flake8: noqa
GenericHeader = 'typedef void(*Il2CppMethodPointer)();\n\nstruct MethodInfo;\n\nstruct VirtualInvokeData\n{\n    Il2CppMethodPointer methodPtr;\n    const MethodInfo* method;\n};\n\nstruct Il2CppType\n{\n    void* data;\n    unsigned int bits;\n};\n\nstruct Il2CppClass;\n\nstruct Il2CppObject\n{\n    Il2CppClass *klass;\n    void *monitor;\n};\n\nunion Il2CppRGCTXData\n{\n    void* rgctxDataDummy;\n    const MethodInfo* method;\n    const Il2CppType* type;\n    Il2CppClass* klass;\n};\n\nstruct Il2CppRuntimeInterfaceOffsetPair\n{\n    Il2CppClass* interfaceType;\n    int32_t offset;\n};\n'
HeaderV29 = 'struct Il2CppClass_1\n{\n    void* image;\n    void* gc_desc;\n    const char* name;\n    const char* namespaze;\n    Il2CppType byval_arg;\n    Il2CppType this_arg;\n    Il2CppClass* element_class;\n    Il2CppClass* castClass;\n    Il2CppClass* declaringType;\n    Il2CppClass* parent;\n    void *generic_class;\n    void* typeMetadataHandle;\n    void* interopData;\n    Il2CppClass* klass;\n    void* fields;\n    void* events;\n    void* properties;\n    void* methods;\n    Il2CppClass** nestedTypes;\n    Il2CppClass** implementedInterfaces;\n    Il2CppRuntimeInterfaceOffsetPair* interfaceOffsets;\n};\n\nstruct Il2CppClass_2\n{\n    Il2CppClass** typeHierarchy;\n    void *unity_user_data;\n    uint32_t initializationExceptionGCHandle;\n    uint32_t cctor_started;\n    uint32_t cctor_finished;\n    size_t cctor_thread;\n    void* genericContainerHandle;\n    uint32_t instance_size;\n    uint32_t actualSize;\n    uint32_t element_size;\n    int32_t native_size;\n    uint32_t static_fields_size;\n    uint32_t thread_static_fields_size;\n    int32_t thread_static_fields_offset;\n    uint32_t flags;\n    uint32_t token;\n    uint16_t method_count;\n    uint16_t property_count;\n    uint16_t field_count;\n    uint16_t event_count;\n    uint16_t nested_type_count;\n    uint16_t vtable_count;\n    uint16_t interfaces_count;\n    uint16_t interface_offsets_count;\n    uint8_t typeHierarchyDepth;\n    uint8_t genericRecursionDepth;\n    uint8_t rank;\n    uint8_t minimumAlignment;\n    uint8_t naturalAligment;\n    uint8_t packingSize;\n    uint8_t bitflags1;\n    uint8_t bitflags2;\n};\n\nstruct Il2CppClass\n{\n    Il2CppClass_1 _1;\n    void* static_fields;\n    Il2CppRGCTXData* rgctx_data;\n    Il2CppClass_2 _2;\n    VirtualInvokeData vtable[255];\n};\n\ntypedef uintptr_t il2cpp_array_size_t;\ntypedef int32_t il2cpp_array_lower_bound_t;\nstruct Il2CppArrayBounds\n{\n    il2cpp_array_size_t length;\n    il2cpp_array_lower_bound_t lower_bound;\n};\n\ntypedef void (*InvokerMethod)(Il2CppMethodPointer, const MethodInfo*, void*, void**, void*);\nstruct MethodInfo\n{\n    Il2CppMethodPointer methodPointer;\n    Il2CppMethodPointer virtualMethodPointer;\n    InvokerMethod invoker_method;\n    const char* name;\n    Il2CppClass *klass;\n    const Il2CppType *return_type;\n    const Il2CppType** parameters;\n    union\n    {\n        const Il2CppRGCTXData* rgctx_data;\n        const void* methodMetadataHandle;\n    };\n    union\n    {\n        const void* genericMethod;\n        const void* genericContainerHandle;\n    };\n    uint32_t token;\n    uint16_t flags;\n    uint16_t iflags;\n    uint16_t slot;\n    uint8_t parameters_count;\n    uint8_t bitflags;\n};\n\n'
HeaderV27 = 'struct Il2CppClass_1\n{\n    void* image;\n    void* gc_desc;\n    const char* name;\n    const char* namespaze;\n    Il2CppType byval_arg;\n    Il2CppType this_arg;\n    Il2CppClass* element_class;\n    Il2CppClass* castClass;\n    Il2CppClass* declaringType;\n    Il2CppClass* parent;\n    void *generic_class;\n    void* typeMetadataHandle;\n    void* interopData;\n    Il2CppClass* klass;\n    void* fields;\n    void* events;\n    void* properties;\n    void* methods;\n    Il2CppClass** nestedTypes;\n    Il2CppClass** implementedInterfaces;\n    Il2CppRuntimeInterfaceOffsetPair* interfaceOffsets;\n};\n\nstruct Il2CppClass_2\n{\n    Il2CppClass** typeHierarchy;\n    void *unity_user_data;\n    uint32_t initializationExceptionGCHandle;\n    uint32_t cctor_started;\n    uint32_t cctor_finished;\n    size_t cctor_thread;\n    void* genericContainerHandle;\n    uint32_t instance_size;\n    uint32_t actualSize;\n    uint32_t element_size;\n    int32_t native_size;\n    uint32_t static_fields_size;\n    uint32_t thread_static_fields_size;\n    int32_t thread_static_fields_offset;\n    uint32_t flags;\n    uint32_t token;\n    uint16_t method_count;\n    uint16_t property_count;\n    uint16_t field_count;\n    uint16_t event_count;\n    uint16_t nested_type_count;\n    uint16_t vtable_count;\n    uint16_t interfaces_count;\n    uint16_t interface_offsets_count;\n    uint8_t typeHierarchyDepth;\n    uint8_t genericRecursionDepth;\n    uint8_t rank;\n    uint8_t minimumAlignment;\n    uint8_t naturalAligment;\n    uint8_t packingSize;\n    uint8_t bitflags1;\n    uint8_t bitflags2;\n};\n\nstruct Il2CppClass\n{\n    Il2CppClass_1 _1;\n    void* static_fields;\n    Il2CppRGCTXData* rgctx_data;\n    Il2CppClass_2 _2;\n    VirtualInvokeData vtable[255];\n};\n\ntypedef uintptr_t il2cpp_array_size_t;\ntypedef int32_t il2cpp_array_lower_bound_t;\nstruct Il2CppArrayBounds\n{\n    il2cpp_array_size_t length;\n    il2cpp_array_lower_bound_t lower_bound;\n};\n\nstruct MethodInfo\n{\n    Il2CppMethodPointer methodPointer;\n    void* invoker_method;\n    const char* name;\n    Il2CppClass *klass;\n    const Il2CppType *return_type;\n    const void* parameters;\n    union\n    {\n        const Il2CppRGCTXData* rgctx_data;\n        const void* methodMetadataHandle;\n    };\n    union\n    {\n        const void* genericMethod;\n        const void* genericContainerHandle;\n    };\n    uint32_t token;\n    uint16_t flags;\n    uint16_t iflags;\n    uint16_t slot;\n    uint8_t parameters_count;\n    uint8_t bitflags;\n};\n\n'
HeaderV242 = 'struct Il2CppClass_1\n{\n    void* image;\n    void* gc_desc;\n    const char* name;\n    const char* namespaze;\n    Il2CppType byval_arg;\n    Il2CppType this_arg;\n    Il2CppClass* element_class;\n    Il2CppClass* castClass;\n    Il2CppClass* declaringType;\n    Il2CppClass* parent;\n    void *generic_class;\n    void* typeDefinition;\n    void* interopData;\n    Il2CppClass* klass;\n    void* fields;\n    void* events;\n    void* properties;\n    void* methods;\n    Il2CppClass** nestedTypes;\n    Il2CppClass** implementedInterfaces;\n    Il2CppRuntimeInterfaceOffsetPair* interfaceOffsets;\n};\n\nstruct Il2CppClass_2\n{\n    Il2CppClass** typeHierarchy;\n    void *unity_user_data;\n    uint32_t initializationExceptionGCHandle;\n    uint32_t cctor_started;\n    uint32_t cctor_finished;\n    size_t cctor_thread;\n    int32_t genericContainerIndex;\n    uint32_t instance_size;\n    uint32_t actualSize;\n    uint32_t element_size;\n    int32_t native_size;\n    uint32_t static_fields_size;\n    uint32_t thread_static_fields_size;\n    int32_t thread_static_fields_offset;\n    uint32_t flags;\n    uint32_t token;\n    uint16_t method_count;\n    uint16_t property_count;\n    uint16_t field_count;\n    uint16_t event_count;\n    uint16_t nested_type_count;\n    uint16_t vtable_count;\n    uint16_t interfaces_count;\n    uint16_t interface_offsets_count;\n    uint8_t typeHierarchyDepth;\n    uint8_t genericRecursionDepth;\n    uint8_t rank;\n    uint8_t minimumAlignment;\n    uint8_t naturalAligment;\n    uint8_t packingSize;\n    uint8_t bitflags1;\n    uint8_t bitflags2;\n};\n\nstruct Il2CppClass\n{\n    Il2CppClass_1 _1;\n    void* static_fields;\n    Il2CppRGCTXData* rgctx_data;\n    Il2CppClass_2 _2;\n    VirtualInvokeData vtable[255];\n};\n\ntypedef uintptr_t il2cpp_array_size_t;\ntypedef int32_t il2cpp_array_lower_bound_t;\nstruct Il2CppArrayBounds\n{\n    il2cpp_array_size_t length;\n    il2cpp_array_lower_bound_t lower_bound;\n};\n\nstruct MethodInfo\n{\n    Il2CppMethodPointer methodPointer;\n    void* invoker_method;\n    const char* name;\n    Il2CppClass *klass;\n    const Il2CppType *return_type;\n    const void* parameters;\n    union\n    {\n        const Il2CppRGCTXData* rgctx_data;\n        const void* methodDefinition;\n    };\n    union\n    {\n        const void* genericMethod;\n        const void* genericContainer;\n    };\n    uint32_t token;\n    uint16_t flags;\n    uint16_t iflags;\n    uint16_t slot;\n    uint8_t parameters_count;\n    uint8_t bitflags;\n};\n\n'
HeaderV241 = 'struct Il2CppClass_1\n{\n    void* image;\n    void* gc_desc;\n    const char* name;\n    const char* namespaze;\n    Il2CppType byval_arg;\n    Il2CppType this_arg;\n    Il2CppClass* element_class;\n    Il2CppClass* castClass;\n    Il2CppClass* declaringType;\n    Il2CppClass* parent;\n    void *generic_class;\n    void* typeDefinition;\n    void* interopData;\n    Il2CppClass* klass;\n    void* fields;\n    void* events;\n    void* properties;\n    void* methods;\n    Il2CppClass** nestedTypes;\n    Il2CppClass** implementedInterfaces;\n    Il2CppRuntimeInterfaceOffsetPair* interfaceOffsets;\n};\n\nstruct Il2CppClass_2\n{\n    Il2CppClass** typeHierarchy;\n    uint32_t initializationExceptionGCHandle;\n    uint32_t cctor_started;\n    uint32_t cctor_finished;\n    uint64_t cctor_thread;\n    int32_t genericContainerIndex;\n    uint32_t instance_size;\n    uint32_t actualSize;\n    uint32_t element_size;\n    int32_t native_size;\n    uint32_t static_fields_size;\n    uint32_t thread_static_fields_size;\n    int32_t thread_static_fields_offset;\n    uint32_t flags;\n    uint32_t token;\n    uint16_t method_count;\n    uint16_t property_count;\n    uint16_t field_count;\n    uint16_t event_count;\n    uint16_t nested_type_count;\n    uint16_t vtable_count;\n    uint16_t interfaces_count;\n    uint16_t interface_offsets_count;\n    uint8_t typeHierarchyDepth;\n    uint8_t genericRecursionDepth;\n    uint8_t rank;\n    uint8_t minimumAlignment;\n    uint8_t naturalAligment;\n    uint8_t packingSize;\n    uint8_t bitflags1;\n    uint8_t bitflags2;\n};\n\nstruct Il2CppClass\n{\n    Il2CppClass_1 _1;\n    void* static_fields;\n    Il2CppRGCTXData* rgctx_data;\n    Il2CppClass_2 _2;\n    VirtualInvokeData vtable[255];\n};\n\ntypedef uintptr_t il2cpp_array_size_t;\ntypedef int32_t il2cpp_array_lower_bound_t;\nstruct Il2CppArrayBounds\n{\n    il2cpp_array_size_t length;\n    il2cpp_array_lower_bound_t lower_bound;\n};\n\nstruct MethodInfo\n{\n    Il2CppMethodPointer methodPointer;\n    void* invoker_method;\n    const char* name;\n    Il2CppClass *klass;\n    const Il2CppType *return_type;\n    const void* parameters;\n    union\n    {\n        const Il2CppRGCTXData* rgctx_data;\n        const void* methodDefinition;\n    };\n    union\n    {\n        const void* genericMethod;\n        const void* genericContainer;\n    };\n    uint32_t token;\n    uint16_t flags;\n    uint16_t iflags;\n    uint16_t slot;\n    uint8_t parameters_count;\n    uint8_t bitflags;\n};\n\n'
HeaderV240 = 'struct Il2CppClass_1\n{\n    void* image;\n    void* gc_desc;\n    const char* name;\n    const char* namespaze;\n    Il2CppType* byval_arg;\n    Il2CppType* this_arg;\n    Il2CppClass* element_class;\n    Il2CppClass* castClass;\n    Il2CppClass* declaringType;\n    Il2CppClass* parent;\n    void *generic_class;\n    void* typeDefinition;\n    void* interopData;\n    void* fields;\n    void* events;\n    void* properties;\n    void* methods;\n    Il2CppClass** nestedTypes;\n    Il2CppClass** implementedInterfaces;\n    Il2CppRuntimeInterfaceOffsetPair* interfaceOffsets;\n};\n\nstruct Il2CppClass_2\n{\n    Il2CppClass** typeHierarchy;\n    uint32_t cctor_started;\n    uint32_t cctor_finished;\n    uint64_t cctor_thread;\n    int32_t genericContainerIndex;\n    int32_t customAttributeIndex;\n    uint32_t instance_size;\n    uint32_t actualSize;\n    uint32_t element_size;\n    int32_t native_size;\n    uint32_t static_fields_size;\n    uint32_t thread_static_fields_size;\n    int32_t thread_static_fields_offset;\n    uint32_t flags;\n    uint32_t token;\n    uint16_t method_count;\n    uint16_t property_count;\n    uint16_t field_count;\n    uint16_t event_count;\n    uint16_t nested_type_count;\n    uint16_t vtable_count;\n    uint16_t interfaces_count;\n    uint16_t interface_offsets_count;\n    uint8_t typeHierarchyDepth;\n    uint8_t genericRecursionDepth;\n    uint8_t rank;\n    uint8_t minimumAlignment;\n    uint8_t packingSize;\n    uint8_t bitflags1;\n    uint8_t bitflags2;\n};\n\nstruct Il2CppClass\n{\n    Il2CppClass_1 _1;\n    void* static_fields;\n    Il2CppRGCTXData* rgctx_data;\n    Il2CppClass_2 _2;\n    VirtualInvokeData vtable[255];\n};\n\ntypedef int32_t il2cpp_array_size_t;\ntypedef int32_t il2cpp_array_lower_bound_t;\nstruct Il2CppArrayBounds\n{\n    il2cpp_array_size_t length;\n    il2cpp_array_lower_bound_t lower_bound;\n};\n\nstruct MethodInfo\n{\n    Il2CppMethodPointer methodPointer;\n    void* invoker_method;\n    const char* name;\n    Il2CppClass *declaring_type;\n    const Il2CppType *return_type;\n    const void* parameters;\n    union\n    {\n        const Il2CppRGCTXData* rgctx_data;\n        const void* methodDefinition;\n    };\n    union\n    {\n        const void* genericMethod;\n        const void* genericContainer;\n    };\n    int32_t customAttributeIndex;\n    uint32_t token;\n    uint16_t flags;\n    uint16_t iflags;\n    uint16_t slot;\n    uint8_t parameters_count;\n    uint8_t bitflags;\n};\n\n'
HeaderV22 = 'struct Il2CppClass_1\n{\n    void* image;\n    void* gc_desc;\n    const char* name;\n    const char* namespaze;\n    Il2CppType* byval_arg;\n    Il2CppType* this_arg;\n    Il2CppClass* element_class;\n    Il2CppClass* castClass;\n    Il2CppClass* declaringType;\n    Il2CppClass* parent;\n    void *generic_class;\n    void* typeDefinition;\n    void* fields;\n    void* events;\n    void* properties;\n    void* methods;\n    Il2CppClass** nestedTypes;\n    Il2CppClass** implementedInterfaces;\n    Il2CppRuntimeInterfaceOffsetPair* interfaceOffsets;\n};\n\nstruct Il2CppClass_2\n{\n    Il2CppClass** typeHierarchy;\n    uint32_t cctor_started;\n    uint32_t cctor_finished;\n    uint64_t cctor_thread;\n    int32_t genericContainerIndex;\n    int32_t customAttributeIndex;\n    uint32_t instance_size;\n    uint32_t actualSize;\n    uint32_t element_size;\n    int32_t native_size;\n    uint32_t static_fields_size;\n    uint32_t thread_static_fields_size;\n    int32_t thread_static_fields_offset;\n    uint32_t flags;\n    uint32_t token;\n    uint16_t method_count;\n    uint16_t property_count;\n    uint16_t field_count;\n    uint16_t event_count;\n    uint16_t nested_type_count;\n    uint16_t vtable_count;\n    uint16_t interfaces_count;\n    uint16_t interface_offsets_count;\n    uint8_t typeHierarchyDepth;\n    uint8_t genericRecursionDepth;\n    uint8_t rank;\n    uint8_t minimumAlignment;\n    uint8_t packingSize;\n    uint8_t bitflags1;\n    uint8_t bitflags2;\n};\n\nstruct Il2CppClass\n{\n    Il2CppClass_1 _1;\n    void* static_fields;\n    Il2CppRGCTXData* rgctx_data;\n    Il2CppClass_2 _2;\n    VirtualInvokeData vtable[255];\n};\n\ntypedef int32_t il2cpp_array_size_t;\ntypedef int32_t il2cpp_array_lower_bound_t;\nstruct Il2CppArrayBounds\n{\n    il2cpp_array_size_t length;\n    il2cpp_array_lower_bound_t lower_bound;\n};\n\nstruct MethodInfo\n{\n    Il2CppMethodPointer methodPointer;\n    void* invoker_method;\n    const char* name;\n    Il2CppClass *declaring_type;\n    const Il2CppType *return_type;\n    const void* parameters;\n    union\n    {\n        const Il2CppRGCTXData* rgctx_data;\n        const void* methodDefinition;\n    };\n    union\n    {\n        const void* genericMethod;\n        const void* genericContainer;\n    };\n    int32_t customAttributeIndex;\n    uint32_t token;\n    uint16_t flags;\n    uint16_t iflags;\n    uint16_t slot;\n    uint8_t parameters_count;\n    uint8_t bitflags;\n};\n\n'

HeaderV35Plus = '''struct Il2CppImage;
struct FieldInfo;
struct EventInfo;
struct PropertyInfo;
struct Il2CppInteropData;
struct Il2CppGenericClass;
struct Il2CppGenericMethod;
typedef void* Il2CppMetadataTypeHandle;
typedef void* Il2CppMetadataGenericContainerHandle;
typedef void* Il2CppMetadataMethodDefinitionHandle;
typedef void (*InvokerMethod)(Il2CppMethodPointer, const MethodInfo*, void*, void**, void*);
struct MethodInfo
{
    Il2CppMethodPointer methodPointer;
    Il2CppMethodPointer virtualMethodPointer;
    InvokerMethod invoker_method;
    const char* name;
    Il2CppClass *klass;
    const Il2CppType *return_type;
    const Il2CppType** parameters;
    union
    {
        const Il2CppRGCTXData* rgctx_data;
        Il2CppMetadataMethodDefinitionHandle methodMetadataHandle;
    };
    union
    {
        const void* genericMethod;
        Il2CppMetadataGenericContainerHandle genericContainerHandle;
    };
    uint32_t token;
    uint16_t flags;
    uint16_t iflags;
    uint16_t slot;
    uint8_t parameters_count;
    uint8_t bitflags;
};
struct Il2CppClass_1
{
    const Il2CppImage* image;
    void* gc_desc;
    const char* name;
    const char* namespaze;
    Il2CppType byval_arg;
    Il2CppType this_arg;
    Il2CppClass* element_class;
    Il2CppClass* castClass;
    Il2CppClass* declaringType;
    Il2CppClass* parent;
    Il2CppGenericClass* generic_class;
    Il2CppMetadataTypeHandle typeMetadataHandle;
    const Il2CppInteropData* interopData;
    Il2CppClass* klass;
    FieldInfo* fields;
    const EventInfo* events;
    const PropertyInfo* properties;
    const MethodInfo** methods;
    Il2CppClass** nestedTypes;
    Il2CppClass** implementedInterfaces;
    Il2CppRuntimeInterfaceOffsetPair* interfaceOffsets;
};
struct Il2CppClass_2
{
    Il2CppClass** typeHierarchy;
    void *unity_user_data;
    uint32_t initializationExceptionGCHandle;
    uint32_t cctor_started;
    uint32_t cctor_finished_or_no_cctor;
    size_t cctor_thread;
    Il2CppMetadataGenericContainerHandle genericContainerHandle;
    uint32_t instance_size;
    uint32_t actualSize;
    uint32_t element_size;
    int32_t native_size;
    uint32_t static_fields_size;
    uint32_t thread_static_fields_size;
    int32_t thread_static_fields_offset;
    uint32_t flags;
    uint32_t token;
    uint16_t method_count;
    uint16_t property_count;
    uint16_t field_count;
    uint16_t event_count;
    uint16_t nested_type_count;
    uint16_t vtable_count;
    uint16_t interfaces_count;
    uint16_t interface_offsets_count;
    uint8_t typeHierarchyDepth;
    uint8_t genericRecursionDepth;
    uint8_t rank;
    uint8_t minimumAlignment;
    uint8_t naturalAligment;
    uint8_t packingSize;
    uint8_t bitflags1;
    uint8_t bitflags2;
};
struct Il2CppClass
{
    Il2CppClass_1 _1;
    void* static_fields;
    Il2CppRGCTXData* rgctx_data;
    Il2CppClass_2 _2;
    VirtualInvokeData vtable[32];
};

typedef uintptr_t il2cpp_array_size_t;
typedef int32_t il2cpp_array_lower_bound_t;
struct Il2CppArrayBounds
{
    il2cpp_array_size_t length;
    il2cpp_array_lower_bound_t lower_bound;
};

'''
