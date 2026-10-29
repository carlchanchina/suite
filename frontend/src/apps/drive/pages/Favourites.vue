<template>
  <GenericPage
    :get-entities="getFavourites"
    :empty="{
      icon: LucideStar,
      title: __('No favourites yet'),
      description: __('You can save your favourites here.'),
    }"
  />
</template>

<script setup>
import { translate as __ } from '@/boot/translation'
import GenericPage from '@/apps/drive/components/GenericPage.vue'
import { getFavourites } from '@/apps/drive/resources/files'
import LucideStar from '~icons/lucide/star'
</script>
