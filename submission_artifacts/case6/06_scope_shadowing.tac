value = 10
enabled = 1
Cjmp (enabled, L0, L1)
Label L0
$scope1:value = 3
$t0 = $scope1:value + 2
$scope1:value = $t0
print $scope1:value
Label L1
print value
