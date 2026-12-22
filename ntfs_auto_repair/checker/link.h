/* SPDX-License-Identifier: GPL-2.0-only */
/* Accept only an unambiguous, reciprocal $I30 / $FILE_NAME pair. */
#include <stddef.h>

static int matching_link(ntfs_inode *parent, ntfs_inode *child, INDEX_ENTRY *entry)
{
    FILE_NAME_ATTR *name = &entry->key.file_name;
    size_t size = le16_to_cpu(entry->key_length);
    u16 actual = le16_to_cpu(child->mrec->sequence_number);
    if (size < sizeof(*name) || size > 576 ||
        size + offsetof(INDEX_ENTRY, key) > le16_to_cpu(entry->length) ||
        !name->file_name_length || size != sizeof(*name) + 2u * name->file_name_length ||
        child->mft_no < FILE_first_user || child->mft_no == parent->mft_no ||
        (parent->mft_no != FILE_root && parent->mft_no < FILE_first_user) ||
        MREF_LE(entry->indexed_file) != child->mft_no ||
        !actual || !MSEQNO_LE(entry->indexed_file) || MSEQNO_LE(entry->indexed_file) == actual ||
        !(parent->mrec->flags & MFT_RECORD_IN_USE) ||
        !(parent->mrec->flags & MFT_RECORD_IS_DIRECTORY) ||
        !(child->mrec->flags & MFT_RECORD_IN_USE) || child->mrec->base_mft_record ||
        le16_to_cpu(child->mrec->link_count) != 1 || child->attr_list ||
        (child->flags & (FILE_ATTR_SYSTEM | FILE_ATTR_REPARSE_POINT)) ||
        (name->file_attributes & (FILE_ATTR_SYSTEM | FILE_ATTR_REPARSE_POINT)) ||
        !!(child->mrec->flags & MFT_RECORD_IS_DIRECTORY) !=
            !!(name->file_attributes & FILE_ATTR_I30_INDEX_PRESENT) ||
        MREF_LE(name->parent_directory) != parent->mft_no ||
        MSEQNO_LE(name->parent_directory) != le16_to_cpu(parent->mrec->sequence_number))
        return 0;

    ntfs_attr_search_ctx *ctx = ntfs_attr_get_search_ctx(child, NULL);
    if (!ctx)
        return 0;
    int match = 0;
    if (!ntfs_attr_lookup(AT_FILE_NAME, NULL, 0, CASE_SENSITIVE, 0, NULL, 0, ctx)) {
        ATTR_RECORD *attr = ctx->attr;
        size_t offset = le16_to_cpu(attr->value_offset);
        if (!attr->non_resident && le32_to_cpu(attr->value_length) == size &&
            offset + size <= le32_to_cpu(attr->length)) {
            const FILE_NAME_ATTR *back = (const FILE_NAME_ATTR *)((u8 *)attr + offset);
            /* ntfscp may leave the cached $FILE_NAME length at zero. Only
             * accept the index length if the actual unnamed stream agrees. */
            size_t start = offsetof(FILE_NAME_ATTR, data_size);
            size_t end = start + sizeof(name->data_size);
            match = !memcmp(back, name, start) &&
                !memcmp((const u8 *)back + end, (const u8 *)name + end, size - end) &&
                (back->data_size == name->data_size ||
                 (!back->data_size && !(child->mrec->flags & MFT_RECORD_IS_DIRECTORY) &&
                  sle64_to_cpu(name->data_size) == child->data_size));
        }
    }
    ntfs_attr_put_search_ctx(ctx);
    return match;
}
