<template>
  <span class="brand"><img width="36" height="36" src="/mark.svg" alt="" />码帮智</span>
</template>
<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-size: 24px;
  font-weight: 900;
  letter-spacing: -1px;
  white-space: nowrap;
}
@media (max-width: 600px) {
  .brand {
    font-size: 21px;
    gap: 7px;
  }
  .brand img {
    width: 31px;
    height: 31px;
  }
}
</style>
